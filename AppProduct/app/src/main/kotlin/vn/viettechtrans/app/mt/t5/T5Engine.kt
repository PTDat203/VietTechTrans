package vn.viettechtrans.app.mt.t5

import ai.onnxruntime.OnnxTensor
import ai.onnxruntime.OrtEnvironment
import ai.onnxruntime.OrtSession
import java.nio.ByteBuffer
import java.nio.FloatBuffer
import java.nio.LongBuffer
import vn.viettechtrans.app.mt.MtPackageManifestV3
import vn.viettechtrans.app.mt.Segmenter
import vn.viettechtrans.app.mt.marian.OutputCleanup
import vn.viettechtrans.app.mt.rules.TextRules

/**
 * Student v2 (Core 9th A10/10, T5) for both directions (docs/contracts/mt_package_v3.md): the graph of
 * tools/mt/build_t5_onnx.py (`If(is_encoder)`: encoder | one decoder step with KV cache, §4, same inputs and outputs as
 * the Marian graph) plus its tokenizer. The direction is chosen per call by the input prefix ("en: " / "vi: ") and the
 * output prefix that is removed ("vi:" / "en:"). Port of `translate` in tools/mt/t5_ref.py with the app policy.
 * Not thread-safe; the translator calls it from a single thread.
 */
class T5Engine(
    model: Model,
    val tokenizer: T5Tokenizer,
    private val dims: Dims,
    private val gen: GreedyParams,
    /** Source ids per model call, prefix and `</s>` included: min(manifest max_input_tokens, TextRules.MAX_SOURCE_IDS). */
    val maxInputTokens: Int,
    threads: Int = 2,
    /** Ranges of the input that R09 must not split: URLs, e-mails, code, technical literals (TextRules.literals). */
    private val protectedRanges: (String) -> List<IntRange> = { emptyList() },
) : AutoCloseable {
    /** Where ONNX Runtime reads model.onnx from. Never a Java byte array: the model is 150-250 MB. */
    sealed interface Model {
        /** A file: ONNX Runtime parses it as a stream, so no copy of the bytes is held while the session is built. */
        data class File(val path: String) : Model

        /**
         * A direct buffer, read only while the session is created: a memory-mapped uncompressed APK asset (outside the
         * Java heap), or T5ModelFiles.readDirect's copy when nothing can be written to storage. Note that on Android
         * `ByteBuffer.allocateDirect` returns a non-movable array inside the Java heap, so that copy counts against it.
         */
        class Buffer(val bytes: ByteBuffer) : Model
    }

    /** KV-cache dimensions of the graph (manifest `model`; A10/10: 10 layers, 12 heads of 64). */
    data class Dims(val layers: Int, val heads: Int, val headDim: Int)

    private val env = OrtEnvironment.getEnvironment()
    private val session: OrtSession = OrtSession.SessionOptions().use { opts ->
        opts.setIntraOpNumThreads(threads)
        opts.setInterOpNumThreads(1)
        opts.setOptimizationLevel(OrtSession.SessionOptions.OptLevel.ALL_OPT)
        // Do not busy-wait between steps: the audio threads share the CPU.
        opts.addConfigEntry("session.intra_op.allow_spinning", "0")
        when (model) {
            is Model.File -> env.createSession(model.path, opts)
            is Model.Buffer -> env.createSession(model.bytes, opts)
        }
    }

    private val layers = dims.layers.toLong()
    private val heads = dims.heads.toLong()
    private val headDim = dims.headDim.toLong()

    class Result(
        /** After [OutputCleanup.collapseRepeats] (R11), segments joined by one space. */
        val text: String,
        val segments: Int,
        val inputTokens: Int,
        val outputTokens: Int,
        val decodeSteps: Int,
        val encoderMs: Long,
        val decoderMs: Long,
        /** Core's prediction (decoded, output prefix removed) before R11, segments joined (evidence: "output thô"). */
        val rawText: String = text,
        /** R11 changed at least one segment (flag repeat_cleanup_applied). */
        val repeatCleanupApplied: Boolean = false,
        /** Source ids of every segment, prefix and `</s>` included (evidence: source_ids). */
        val sourceIds: List<IntArray> = emptyList(),
        /** Generated ids of every segment (decoder start excluded, `</s>` included when produced). */
        val outputIds: List<IntArray> = emptyList(),
        /** Per segment: the model generated `</s>` (Core: eos_found). */
        val eosFound: List<Boolean> = emptyList(),
        /** Per segment: the output reached its cap, also when `</s>` is the last allowed token (Core: cap_hit). */
        val capHit: List<Boolean> = emptyList(),
        /** [T5Tokenizer.unreadable] of the text: characters the model reads as `<unk>`, so the output cannot keep them. */
        val unreadable: List<String> = emptyList(),
        /** The part of [unreadable] that loses more than drawing marks ([T5Tokenizer.Unreadable.content]). */
        val unreadableContent: List<String> = unreadable,
        /** Characters the model reads as something else, so the output cannot keep them as typed either ([T5Tokenizer.Unreadable.rewritten]). */
        val rewritten: List<String> = emptyList(),
    ) {
        /** R10: a segment stopped at its cap without `</s>`, so the translation may be cut short (contract §6). */
        val unfinished: Boolean get() = eosFound.any { !it }
    }

    /**
     * [text] (already normalized) translated with [inputPrefix] before every segment and "[outputLanguage]:" removed
     * from every decoded output. [checkCancelled] runs before every decoder step and may throw to abort.
     */
    fun translate(text: String, inputPrefix: String, outputLanguage: String, checkCancelled: () -> Unit = {}): Result {
        var inTok = 0
        var outTok = 0
        var steps = 0
        var encMs = 0L
        var decMs = 0L
        val ids = ArrayList<IntArray>()
        val outIds = ArrayList<IntArray>()
        val raw = ArrayList<String>()
        val eos = ArrayList<Boolean>()
        val cap = ArrayList<Boolean>()
        val parts = segment(text, inputPrefix).map { seg ->
            val src = tokenizer.encode(inputPrefix + seg)
            val out = generate(src, checkCancelled)
            ids += src
            outIds += out.ids
            eos += out.eosFound
            cap += out.capHit
            inTok += src.size
            outTok += out.ids.size
            steps += out.steps
            encMs += out.encoderMs
            decMs += out.decoderMs
            val decoded = removeOutputPrefix(tokenizer.decode(out.ids), outputLanguage)
            raw += decoded
            OutputCleanup.collapseRepeats(decoded)
        }
        val unreadable = tokenizer.unreadable(text)
        return Result(
            parts.filter { it.isNotEmpty() }.joinToString(" "), parts.size, inTok, outTok, steps, encMs, decMs,
            rawText = raw.filter { it.isNotEmpty() }.joinToString(" "),
            repeatCleanupApplied = parts.indices.any { parts[it] != raw[it] },
            sourceIds = ids,
            outputIds = outIds,
            eosFound = eos,
            capHit = cap,
            unreadable = unreadable.all,
            unreadableContent = unreadable.content,
            rewritten = unreadable.rewritten,
        )
    }

    /** Policy R09 for this engine ([segmenter]); [protectedRanges] are never split. */
    internal fun segment(text: String, inputPrefix: String): List<String> =
        segmenter(tokenizer, inputPrefix, maxInputTokens, protectedRanges).segment(text)

    class Generated(
        /** Without the decoder start token; ends with `</s>` when the model produced it. */
        val ids: IntArray,
        val eosFound: Boolean,
        val capHit: Boolean,
        val steps: Int,
        /** The app cap this source got ([GreedyParams.maxNewTokensFor]). */
        val maxNewTokens: Int,
        val encoderMs: Long,
        val decoderMs: Long,
    ) {
        /** R10: stopped by the cap before `</s>`. */
        val unfinished: Boolean get() = !eosFound
    }

    /** Greedy decoding ([greedyDecode]) of one tokenized source (prefix first, `</s>` last, ≤ [maxInputTokens] ids). */
    fun generate(src: IntArray, checkCancelled: () -> Unit = {}): Generated {
        require(src.isNotEmpty() && src.size <= maxInputTokens) { "Input ${src.size} ids, limit $maxInputTokens" }
        val maxNew = gen.maxNewTokensFor(src.size)
        val owned = ArrayList<AutoCloseable>()
        fun <T : AutoCloseable> T.own(): T = also { owned += it }
        try {
            val t0 = System.nanoTime()
            val isDecoder = OnnxTensor.createTensor(env, false).own()
            val emptyPast = floats(longArrayOf(layers, 1, heads, 0, headDim)).own()
            // Greedy keeps one hypothesis: the cache is never reordered.
            val beamIdx = longs(longArrayOf(0), longArrayOf(1)).own()
            val encoded = session.run(
                mapOf(
                    INPUT_IDS to longs(LongArray(src.size) { src[it].toLong() }, longArrayOf(1, src.size.toLong())).own(),
                    IS_ENCODER to OnnxTensor.createTensor(env, true).own(),
                    PAST_K to emptyPast,
                    PAST_V to emptyPast,
                    BEAM_IDX to beamIdx,
                    CROSS_K_T to floats(longArrayOf(layers, 1, heads, headDim, 0)).own(),
                    CROSS_V to floats(longArrayOf(layers, 1, heads, 0, headDim)).own(),
                ),
                setOf(OUT_K, OUT_V),
            ).own()
            val crossK = encoded.tensor(OUT_K)
            val crossV = encoded.tensor(OUT_V)
            val t1 = System.nanoTime()

            // The previous step's outputs are the next step's cache; each result is closed once the next one exists.
            var past: OrtSession.Result? = null
            val out = try {
                greedyDecode(gen.decoderStartId, gen.eosId, maxNew, { token ->
                    longs(longArrayOf(token.toLong()), longArrayOf(1, 1)).use { ids ->
                        val prev = past
                        val res = session.run(
                            mapOf(
                                INPUT_IDS to ids,
                                IS_ENCODER to isDecoder,
                                PAST_K to (prev?.tensor(OUT_K) ?: emptyPast),
                                PAST_V to (prev?.tensor(OUT_V) ?: emptyPast),
                                BEAM_IDX to beamIdx,
                                CROSS_K_T to crossK,
                                CROSS_V to crossV,
                            ),
                        )
                        past = res
                        prev?.close()
                        scores(res.tensor(LOGPROBS))
                    }
                }, checkCancelled)
            } finally {
                past?.close()
            }
            val t2 = System.nanoTime()
            return Generated(out.ids, out.eosFound, out.capHit, out.steps, maxNew, (t1 - t0) / 1_000_000, (t2 - t1) / 1_000_000)
        } finally {
            owned.asReversed().forEach { runCatching { it.close() } }
        }
    }

    /** Log-probs of the single hypothesis ([1, V]); ORT already returns them as a heap copy, used without copying again. */
    private fun scores(t: OnnxTensor): FloatArray {
        val buf = t.floatBuffer
        if (buf.hasArray() && buf.arrayOffset() == 0 && buf.position() == 0 && buf.remaining() == buf.array().size) return buf.array()
        return FloatArray(buf.remaining()).also { buf.get(it) }
    }

    private fun OrtSession.Result.tensor(name: String): OnnxTensor =
        get(name).orElseThrow { IllegalStateException("Graph output $name missing") } as OnnxTensor

    private fun longs(values: LongArray, shape: LongArray) = OnnxTensor.createTensor(env, LongBuffer.wrap(values), shape)

    private fun floats(shape: LongArray) = OnnxTensor.createTensor(env, FloatBuffer.allocate(0), shape)

    override fun close() = session.close()

    companion object {
        // Graph inputs and outputs (contract §4).
        const val INPUT_IDS = "input_ids"
        const val IS_ENCODER = "is_encoder"
        const val PAST_K = "past_k"
        const val PAST_V = "past_v"
        const val BEAM_IDX = "beam_idx"
        const val CROSS_K_T = "cross_k_t"
        const val CROSS_V = "cross_v"
        const val OUT_K = "out_k"
        const val OUT_V = "out_v"
        const val LOGPROBS = "logprobs"

        /**
         * Policy R09 ([Segmenter]) as the engine applies it: a piece fits when [inputPrefix] + piece + `</s>` is at most
         * [maxInputTokens] ids, the same ids the model then receives.
         */
        fun segmenter(tokenizer: T5Tokenizer, inputPrefix: String, maxInputTokens: Int, protectedRanges: (String) -> List<IntRange>) =
            Segmenter({ piece -> tokenizer.encode(inputPrefix + piece).size <= maxInputTokens }, protectedRanges)

        /** The tokenizer of a v3 package; [read] returns the bytes of a package file (path relative to `assets/mt/`). */
        fun tokenizer(manifest: MtPackageManifestV3, read: (String) -> ByteArray): T5Tokenizer {
            val t = manifest.tokenizer
            return T5Tokenizer.load(
                vocab = read(t.vocab),
                merges = read(t.merges),
                charsmap = read(t.charsmap),
                specialTokens = t.specialTokens.map { T5Tokenizer.SpecialToken(it.id, it.content) },
                padId = t.padId,
                eosId = t.eosId,
                unkId = t.unkId,
                fuseUnk = t.fuseUnk,
            )
        }

        /** The engine of a v3 package wired as the app runs it (T5Translator, DeviceCheck, JVM golden tests). */
        fun create(
            manifest: MtPackageManifestV3,
            model: Model,
            read: (String) -> ByteArray,
            threads: Int = 2,
            protectedRanges: (String) -> List<IntRange> = { emptyList() },
        ): T5Engine {
            val m = manifest.model
            return T5Engine(
                model,
                tokenizer(manifest, read),
                Dims(m.layers, m.heads, m.headDim),
                GreedyParams.of(manifest.generation),
                // R09: at most 500 source ids per call; Core evaluated sources up to 605 ids (Test).
                minOf(manifest.inputLengthPolicy.maxInputTokens, TextRules.MAX_SOURCE_IDS),
                threads,
                protectedRanges,
            )
        }
    }
}
