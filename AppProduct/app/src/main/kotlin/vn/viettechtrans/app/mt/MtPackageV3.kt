package vn.viettechtrans.app.mt

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement

/**
 * `assets/mt/manifest.json` schema 3.0 (docs/contracts/mt_package_v3.md §3): Student v2 = Core 9th A10/10, one T5
 * graph for both directions, chosen by the input prefix. Written by tools/mt/package_mt.py. Unknown optional fields
 * are ignored; a missing required field fails [parse]. Provenance blocks the app only copies into evidence
 * (`quantization`, `source`, `quality`) stay raw JSON.
 */
@Serializable
data class MtPackageManifestV3(
    @SerialName("schema_version") val schemaVersion: String,
    @SerialName("package_id") override val packageId: String,
    @SerialName("package_version") override val packageVersion: String,
    @SerialName("created_at_utc") val createdAtUtc: String,
    @SerialName("model_role") val modelRole: String,
    val architecture: String,
    val runtime: MtPackageManifest.Runtime,
    val quantization: JsonElement,
    @SerialName("input_normalization") val inputNormalization: String,
    val model: Model,
    val tokenizer: Tokenizer,
    val generation: Generation,
    override val directions: Map<String, DirectionSpec>,
    @SerialName("input_length_policy") val inputLengthPolicy: MtPackageManifest.InputLengthPolicy,
    val glossary: Glossary? = null,
    val source: JsonElement? = null,
    val quality: JsonElement? = null,
    override val files: List<MtPackageManifest.FileEntry>,
    @SerialName("core_refs") val coreRefs: List<MtPackageManifest.CoreRef> = emptyList(),
    @SerialName("license_notes") val licenseNotes: String,
) : MtPackage {
    /** The graph of tools/mt/build_t5_onnx.py and the dimensions of its KV-cache inputs (contract §4). */
    @Serializable
    data class Model(
        val file: String,
        val layers: Int,
        val heads: Int,
        @SerialName("head_dim") val headDim: Int,
        @SerialName("d_model") val dModel: Int,
        @SerialName("vocab_size") val vocabSize: Int,
    )

    /** Files of tools/mt/t5_tokenizer_fixtures.py `export_tokenizer_files` and the ids t5.T5Tokenizer needs (§5). */
    @Serializable
    data class Tokenizer(
        val type: String,
        val vocab: String,
        val merges: String,
        val charsmap: String,
        @SerialName("vocab_size") val vocabSize: Int,
        @SerialName("pad_id") val padId: Int,
        @SerialName("eos_id") val eosId: Int,
        @SerialName("unk_id") val unkId: Int,
        @SerialName("fuse_unk") val fuseUnk: Boolean,
        @SerialName("special_tokens") val specialTokens: List<SpecialToken>,
    )

    @Serializable
    data class SpecialToken(val id: Int, val content: String)

    /** Core 9's decoding (§6): greedy, max_new_tokens 391; the app caps it further per source length (R10). */
    @Serializable
    data class Generation(
        val strategy: String,
        @SerialName("max_new_tokens") val maxNewTokens: Int,
        @SerialName("decoder_start_token_id") val decoderStartTokenId: Int,
        @SerialName("eos_token_id") val eosTokenId: Int,
        @SerialName("pad_token_id") val padTokenId: Int,
    )

    /**
     * Direction control of the shared model: [inputPrefix] goes before the source text, [outputPrefix] is removed from
     * the start of the decoded output. [model] and [goldenFile] repeat the shared files (one interface for v2 and v3).
     */
    @Serializable
    data class DirectionSpec(
        @SerialName("input_prefix") val inputPrefix: String,
        @SerialName("output_prefix") val outputPrefix: String,
        override val model: String,
        @SerialName("golden_file") override val goldenFile: String,
    ) : MtPackage.DirectionInfo

    /** Core's glossary bundle, copied byte for byte (§7): [sha256] is both the bundle's and the listed file's hash. */
    @Serializable
    data class Glossary(
        val file: String,
        val sha256: String,
        val version: Int? = null,
        val revision: String? = null,
        val complete: Boolean? = null,
        val entries: Int? = null,
    )

    companion object {
        private val json = Json { ignoreUnknownKeys = true }

        /** Throws [kotlinx.serialization.SerializationException] or [IllegalArgumentException]. */
        fun parse(text: String): MtPackageManifestV3 = json.decodeFromString(serializer(), text)
    }
}

/**
 * Structural checks of docs/contracts/mt_package_v3.md: everything t5.T5Engine and t5.T5Tokenizer assume must be what
 * the package declares. As for v2, file hashes are checked by tools/check_apk.py and when the model is copied out of
 * the APK (t5.T5ModelFiles), so opening the app never inflates the model.
 */
object MtPackageV3Validator {
    const val SUPPORTED_MAJOR = 3
    const val ARCHITECTURE = "T5"
    const val TOKENIZER_TYPE = "t5_bpe_metaspace"
    const val STRATEGY = "greedy"
    const val ON_EXCEED = "split_sentences"

    /** input_prefix and output_prefix of each direction (§1; Core's phase02 data.py and validation.remove_prefix). */
    val PREFIXES: Map<String, Pair<String, String>> = mapOf(
        Direction.EN_TO_VI.id to ("en: " to "vi:"),
        Direction.VI_TO_EN.id to ("vi: " to "en:"),
    )

    /**
     * Returns problems in Vietnamese; empty means valid.
     * [exists] tells whether `assets/mt/<path>` is in the APK.
     */
    fun validate(m: MtPackageManifestV3, exists: (String) -> Boolean): List<String> {
        val problems = mutableListOf<String>()
        fun check(ok: Boolean, message: () -> String) {
            if (!ok) problems += message()
        }
        val v2 = MtPackageValidator

        val schema = v2.SCHEMA_RE.matchEntire(m.schemaVersion)
        check(schema != null && schema.groupValues[1].toInt() == SUPPORTED_MAJOR) {
            "schema_version ${m.schemaVersion}: gói T5 phải là major $SUPPORTED_MAJOR"
        }
        check(v2.ID_RE.matches(m.packageId)) { "package_id không hợp lệ: ${m.packageId}" }
        check(v2.SEMVER_RE.matches(m.packageVersion)) { "package_version không phải semver: ${m.packageVersion}" }
        check(v2.UTC_RE.matches(m.createdAtUtc)) { "created_at_utc phải là ISO-8601 +00:00: ${m.createdAtUtc}" }
        check(m.modelRole == "main_core") { "model_role phải là main_core: ${m.modelRole}" }
        check(m.architecture == ARCHITECTURE) { "architecture phải là $ARCHITECTURE: ${m.architecture}" }
        check(m.runtime.engine == "onnxruntime") { "runtime.engine phải là onnxruntime: ${m.runtime.engine}" }
        check(m.runtime.executionProvider == "cpu") { "runtime.execution_provider phải là cpu" }
        check(m.runtime.abis.isNotEmpty() && v2.ABIS.containsAll(m.runtime.abis)) {
            "runtime.abis phải là tập con khác rỗng của ${v2.ABIS}: ${m.runtime.abis}"
        }
        check(m.inputNormalization == MtInputNormalizer.ID) {
            "input_normalization phải là ${MtInputNormalizer.ID}: ${m.inputNormalization}"
        }

        val model = m.model
        check(listOf(model.layers, model.heads, model.headDim, model.dModel, model.vocabSize).all { it > 0 }) {
            "model: layers, heads, head_dim, d_model, vocab_size phải > 0"
        }

        val t = m.tokenizer
        // An id must exist for the tokenizer (vocab.txt) and for the graph (embedding rows, log-prob columns).
        fun inVocab(id: Int) = id >= 0 && id < t.vocabSize && id < model.vocabSize
        check(t.type == TOKENIZER_TYPE) { "tokenizer.type không hỗ trợ: ${t.type}" }
        check(listOf(t.padId, t.eosId, t.unkId).all(::inVocab)) { "tokenizer: pad_id/eos_id/unk_id nằm ngoài vocab" }
        check(t.specialTokens.isNotEmpty() && t.specialTokens.all { inVocab(it.id) && it.content.isNotEmpty() }) {
            "tokenizer.special_tokens rỗng, có id ngoài vocab hoặc nội dung rỗng"
        }
        check(t.specialTokens.distinctBy { it.id }.size == t.specialTokens.size) { "tokenizer.special_tokens có id trùng" }
        // decode(skip_special_tokens=True) drops exactly the special tokens: pad, EOS and unk must be among them.
        check(listOf(t.padId, t.eosId, t.unkId).all { id -> t.specialTokens.any { it.id == id } }) {
            "tokenizer.special_tokens phải gồm pad_id, eos_id, unk_id"
        }

        val g = m.generation
        check(g.strategy == STRATEGY) { "generation.strategy phải là $STRATEGY: ${g.strategy}" }
        check(g.maxNewTokens > 0) { "generation.max_new_tokens phải > 0" }
        check(listOf(g.decoderStartTokenId, g.eosTokenId, g.padTokenId).all(::inVocab)) {
            "generation: decoder_start_token_id/eos_token_id/pad_token_id nằm ngoài vocab"
        }
        check(g.eosTokenId == t.eosId) { "generation.eos_token_id (${g.eosTokenId}) phải bằng tokenizer.eos_id (${t.eosId})" }

        check(m.directions.keys == PREFIXES.keys) { "directions phải đúng hai chiều ${PREFIXES.keys}: ${m.directions.keys}" }
        for ((id, d) in m.directions) {
            val (input, output) = PREFIXES[id] ?: continue
            check(d.inputPrefix == input) { "$id: input_prefix phải là \"$input\"" }
            check(d.outputPrefix == output) { "$id: output_prefix phải là \"$output\"" }
            check(d.model == model.file) { "$id: model phải là ${model.file} (một mô hình cho hai chiều)" }
        }
        check(m.inputLengthPolicy.maxInputTokens > 0) { "input_length_policy.max_input_tokens phải > 0" }
        check(m.inputLengthPolicy.onExceed == ON_EXCEED) { "input_length_policy.on_exceed không hỗ trợ: ${m.inputLengthPolicy.onExceed}" }

        val listed = m.files.associateBy { it.path }
        check(listed.size == m.files.size) { "files[] có path trùng" }
        for (entry in m.files) {
            check(MtPackageValidator.isSafeRelativePath(entry.path)) { "path không an toàn: ${entry.path}" }
            check(entry.bytes > 0) { "${entry.path}: bytes phải > 0" }
            check(v2.SHA256_RE.matches(entry.sha256)) { "${entry.path}: sha256 phải là 64 ký tự hex thường" }
            check(exists(entry.path)) { "thiếu file trong assets/mt: ${entry.path}" }
        }
        val referenced = mutableListOf(m.licenseNotes, model.file, t.vocab, t.merges, t.charsmap)
        m.directions.values.forEach { referenced += listOf(it.model, it.goldenFile) }
        m.glossary?.let { gl ->
            referenced += gl.file
            check(v2.SHA256_RE.matches(gl.sha256)) { "glossary.sha256 phải là 64 ký tự hex thường" }
            val fileSha = listed[gl.file]?.sha256
            check(fileSha == null || fileSha == gl.sha256) { "glossary.sha256 khác sha256 của ${gl.file} trong files[]" }
            check(gl.entries == null || gl.entries >= 0) { "glossary.entries phải >= 0" }
        }
        for (path in referenced.distinct()) {
            check(path in listed) { "file được tham chiếu nhưng không có trong files[]: $path" }
        }
        for (ref in m.coreRefs) {
            check(v2.SHA256_RE.matches(ref.sha256)) { "core_refs ${ref.path}: sha256 không hợp lệ" }
        }
        return problems
    }
}
