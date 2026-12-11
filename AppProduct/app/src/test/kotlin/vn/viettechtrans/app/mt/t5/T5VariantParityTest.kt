package vn.viettechtrans.app.mt.t5

import java.io.File
import java.io.RandomAccessFile
import java.nio.channels.FileChannel
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import vn.viettechtrans.app.mt.t5.T5PackageFixtures.bool
import vn.viettechtrans.app.mt.t5.T5PackageFixtures.ints
import vn.viettechtrans.app.mt.t5.T5PackageFixtures.text

/**
 * Kotlin [T5Tokenizer] + [T5Engine] on desktop ONNX Runtime against tools/mt/t5_ref.py on the same graphs, before any
 * package is built: the Phase 03 Validation sample of evidence/phase04/mt_core9_variants (`<variant>.predictions.jsonl`
 * of `t5_ref.py compare`, 2 intra-op threads, both directions) must come out id for id under the app cap (R10), with the
 * same unfinished flags and the same text after the output prefix is removed. Needs the graphs of
 * tools/mt/build_t5_onnx.py in .cache/mt/core9 (not in git) and the tokenizer fixtures; skipped otherwise.
 * By default every 8th row of the variant the installed package uses (else q4r_b16c); with the environment variable
 * VTT_T5_PARITY=full, every row of every variant found. VTT_T5_PARITY_VARIANTS=q44_b16c,q44_b32c limits the run to those
 * variants (every 8th row, or every row with VTT_T5_PARITY=full).
 */
class T5VariantParityTest {
    private val modelsDir = File("../.cache/mt/core9")
    private val evidenceDir = File("../evidence/phase04/mt_core9_variants")
    private val full = System.getenv("VTT_T5_PARITY") == "full"
    private val chosen = System.getenv("VTT_T5_PARITY_VARIANTS")?.split(',')?.map { it.trim() }?.filter { it.isNotEmpty() }?.toSet()

    private val prefix = mapOf("en_to_vi" to "en: ", "vi_to_en" to "vi: ")
    private val outputLanguage = mapOf("en_to_vi" to "vi", "vi_to_en" to "en")

    private fun meta(name: String): JsonObject = Json.parseToJsonElement(File(evidenceDir, "$name.meta.json").readText()).jsonObject

    /** Variants whose graph and evidence are both here, the graph being the one the evidence measured (same size). */
    private fun variants(): List<String> {
        val all = modelsDir.listFiles().orEmpty().map { it.name }.filter { it.endsWith(".onnx") }.map { it.removeSuffix(".onnx") }.sorted()
            .filter { File(evidenceDir, "$it.predictions.jsonl").isFile && File(evidenceDir, "$it.meta.json").isFile }
            .filter { meta(it).getValue("bytes").jsonPrimitive.long == File(modelsDir, "$it.onnx").length() }
        if (chosen != null) return all.filter { it in chosen }
        if (full) return all
        val packaged = if (T5PackageFixtures.installed) T5PackageFixtures.manifest.files.firstOrNull { it.path == T5PackageFixtures.manifest.model.file }?.sha256 else null
        val preferred = all.firstOrNull { packaged != null && meta(it)["sha256"]?.jsonPrimitive?.content == packaged } ?: DEFAULT_VARIANT
        return all.filter { it == preferred }
    }

    private fun requireInputs(): Pair<T5Tokenizer, List<String>> {
        val tok = T5PackageFixtures.tokenizer
        val variants = if (tok == null) emptyList() else variants()
        assumeTrue("Graphs in .cache/mt/core9 with their evidence, or the tokenizer fixtures, missing", tok != null && variants.isNotEmpty())
        return tok!! to variants
    }

    /** The engine the evidence describes: contract §1/§6 dimensions and decoding, sources up to Core's 605 ids. */
    private fun engine(model: T5Engine.Model, tok: T5Tokenizer, threads: Int) =
        T5Engine(model, tok, T5Engine.Dims(10, 12, 64), GreedyParams(391, 0, 1), maxInputTokens = 605, threads = threads)

    /** Mismatches of [row] (empty when the engine reproduces it). */
    private fun check(engine: T5Engine, row: JsonObject): List<String> {
        val d = text(row, "direction")
        val label = text(row, "key")
        val src = engine.tokenizer.encode(prefix.getValue(d) + text(row, "source"))
        if (src.size != row.getValue("src_tokens").jsonPrimitive.int) return listOf("$label: ${src.size} source ids, reference ${row["src_tokens"]}")
        val out = engine.generate(src)
        val cap = row.getValue("app_max_new_tokens").jsonPrimitive.int
        val expected = ints(row, "output_ids").take(cap).toIntArray()
        val problems = mutableListOf<String>()
        if (out.maxNewTokens != cap) problems += "$label: cap ${out.maxNewTokens} != $cap"
        if (!expected.contentEquals(out.ids)) {
            val at = expected.indices.firstOrNull { it >= out.ids.size || expected[it] != out.ids[it] } ?: expected.size
            problems += "$label: ids differ at $at: reference ${expected.drop(at).take(6)} kotlin ${out.ids.drop(at).take(6)}"
        }
        if (out.unfinished != bool(row, "app_unfinished")) problems += "$label: unfinished ${out.unfinished} != ${row["app_unfinished"]}"
        val textOut = removeOutputPrefix(engine.tokenizer.decode(out.ids), outputLanguage.getValue(d))
        if (textOut != text(row, "app_prediction")) problems += "$label: text \"$textOut\" != \"${text(row, "app_prediction")}\""
        return problems
    }

    @Test
    fun kotlinEngineReproducesTheReference() {
        val (tok, variants) = requireInputs()
        val failures = mutableListOf<String>()
        for (name in variants) {
            val rows = T5PackageFixtures.lines(File(evidenceDir, "$name.predictions.jsonl")).filterIndexed { i, _ -> full || i % STRIDE == 0 }
            val threads = meta(name)["intra_op_threads"]?.jsonPrimitive?.int ?: 2
            val t0 = System.nanoTime()
            var bad = 0
            engine(T5Engine.Model.File(File(modelsDir, "$name.onnx").absolutePath), tok, threads).use { engine ->
                for (row in rows) {
                    val p = check(engine, row)
                    if (p.isNotEmpty()) bad++
                    failures += p.map { "[$name] $it" }
                }
            }
            println("T5VariantParityTest $name: ${rows.size - bad}/${rows.size} rows equal (${(System.nanoTime() - t0) / 1_000_000} ms)")
        }
        assertEquals("${failures.size} mismatches\n" + failures.take(20).joinToString("\n"), 0, failures.size)
    }

    /** T5Engine.Model.Buffer (createSession(ByteBuffer), the memory-mapped asset path) gives the same session. */
    @Test
    fun memoryMappedModelGivesTheSameIds() {
        val (tok, variants) = requireInputs()
        val name = variants.first()
        val mapped = RandomAccessFile(File(modelsDir, "$name.onnx"), "r").use { f -> f.channel.map(FileChannel.MapMode.READ_ONLY, 0, f.length()) }
        assertTrue(mapped.isDirect)
        val rows = T5PackageFixtures.lines(File(evidenceDir, "$name.predictions.jsonl")).filterIndexed { i, _ -> i % 50 == 1 }
        engine(T5Engine.Model.Buffer(mapped), tok, threads = 2).use { engine ->
            assertEquals(emptyList<String>(), rows.flatMap { check(engine, it) })
        }
    }

    private companion object {
        const val DEFAULT_VARIANT = "q4r_b16c"
        const val STRIDE = 8
    }
}
