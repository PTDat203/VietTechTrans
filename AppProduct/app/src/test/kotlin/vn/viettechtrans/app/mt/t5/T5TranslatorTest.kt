package vn.viettechtrans.app.mt.t5

import java.io.File
import kotlinx.coroutines.delay
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.JsonNull
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import vn.viettechtrans.app.mt.Direction
import vn.viettechtrans.app.mt.MtPackageManifest
import vn.viettechtrans.app.mt.MtPackageManifestV3
import vn.viettechtrans.app.mt.TranslatorStatus
import vn.viettechtrans.app.mt.marian.OutputCleanup
import vn.viettechtrans.app.mt.t5.T5PackageFixtures.text

/**
 * [T5Translator] on desktop ONNX Runtime with a graph of .cache/mt/core9 (tools/mt/build_t5_onnx.py, not in git; skipped
 * without it): both directions from one engine with their prefixes and the result fields the app logs, and the RAM
 * lifecycle (a direction swap keeps the model, nothing wanted frees it after the grace period, releasing every
 * direction frees it at once, close right after a partial release is clean).
 */
class T5TranslatorTest {
    private val modelFile = File("../.cache/mt/core9/q4r_b16c.onnx")
    private val evidence = File("../evidence/phase04/mt_core9_variants/q4r_b16c.predictions.jsonl")

    /** The fields T5Translator reads, with the contract's values; the engine itself comes from the loader. */
    private val manifest = MtPackageManifestV3(
        schemaVersion = "3.0", packageId = "vtt-core9-a10-test", packageVersion = "2.0.0", createdAtUtc = "2026-12-10T00:00:00+00:00",
        modelRole = "main_core", architecture = "T5", runtime = MtPackageManifest.Runtime("onnxruntime", "1.30.0", "cpu", listOf("x86_64")),
        quantization = JsonNull, inputNormalization = "phase01_nfc_whitespace_v1",
        model = MtPackageManifestV3.Model("model.onnx", 10, 12, 64, 768, 50048),
        tokenizer = MtPackageManifestV3.Tokenizer(
            "t5_bpe_metaspace", "tokenizer/vocab.txt", "tokenizer/merges.txt", "tokenizer/charsmap.bin", 50048, 0, 1, 2, true, emptyList(),
        ),
        generation = MtPackageManifestV3.Generation("greedy", 391, 0, 1, 0),
        directions = mapOf(
            "en_to_vi" to MtPackageManifestV3.DirectionSpec("en: ", "vi:", "model.onnx", "golden.jsonl"),
            "vi_to_en" to MtPackageManifestV3.DirectionSpec("vi: ", "en:", "model.onnx", "golden.jsonl"),
        ),
        inputLengthPolicy = MtPackageManifest.InputLengthPolicy(605, "split_sentences"),
        files = listOf(MtPackageManifest.FileEntry("model.onnx", 1, "0".repeat(64))),
        licenseNotes = "LICENSE_NOTES.md",
    )

    private fun requireModel(): T5Tokenizer {
        val tok = T5PackageFixtures.tokenizer
        assumeTrue("No .cache/mt/core9/q4r_b16c.onnx or no tokenizer fixtures: run tools/mt/build_t5_onnx.py", modelFile.isFile && tok != null)
        return tok!!
    }

    private fun translator(tok: T5Tokenizer, keepMs: Long, loads: IntArray) = T5Translator(manifest, keepMs) {
        loads[0]++
        T5Engine(T5Engine.Model.File(modelFile.absolutePath), tok, T5Engine.Dims(10, 12, 64), GreedyParams(391, 0, 1), maxInputTokens = 500)
    }

    private suspend fun T5Translator.awaitStatus(expected: TranslatorStatus, timeoutMs: Long) {
        val deadline = System.nanoTime() + timeoutMs * 1_000_000
        while (status.value != expected && System.nanoTime() < deadline) delay(20)
        assertEquals(expected, status.value)
    }

    @Test
    fun bothDirectionsShareOneEngine() = runBlocking {
        val tok = requireModel()
        val loads = IntArray(1)
        val t = translator(tok, keepMs = 300, loads = loads)
        try {
            assertEquals("core-mt:vtt-core9-a10-test", t.info.id)
            assertEquals(Direction.entries.toSet(), t.info.directions)
            assertEquals(TranslatorStatus.NotPrepared, t.status.value)
            t.prepare(setOf(Direction.EN_TO_VI))
            t.prepare(setOf(Direction.VI_TO_EN))
            assertEquals(TranslatorStatus.Ready, t.status.value)
            // Two Validation rows per direction, as tools/mt/t5_ref.py translated them on the same graph.
            val rows = T5PackageFixtures.lines(evidence).groupBy { text(it, "direction") }.values.flatMap { it.take(2) }
            for (row in rows) {
                val r = t.translate(Direction.fromId(text(row, "direction")), text(row, "source"))
                assertEquals(text(row, "app_prediction"), r.rawText)
                assertEquals(OutputCleanup.collapseRepeats(r.rawText!!), r.text)
                assertEquals(
                    setOf("encoder_ms", "decoder_ms", "decode_steps", "input_tokens", "output_tokens", "segments", "unfinished_segments"),
                    r.details.keys,
                )
                assertEquals(row.getValue("src_tokens").jsonPrimitive.int, r.sourceIds.single().size)
                assertEquals(r.sourceIds.single().size.toLong(), r.details["input_tokens"])
                assertEquals(1L, r.details["segments"])
                assertEquals(0L, r.details["unfinished_segments"])
                assertFalse(r.unfinished)
            }
            assertEquals(1, loads[0])
        } finally {
            t.close()
        }
    }

    @Test
    fun directionSwapKeepsTheModelUntilNothingIsWanted() = runBlocking {
        val tok = requireModel()
        val loads = IntArray(1)
        val t = translator(tok, keepMs = 400, loads = loads)
        try {
            t.prepare(setOf(Direction.EN_TO_VI))
            // TranslatorRegistry.retainOnly(VI_TO_EN): release the old direction, then prepare the new one.
            t.release(setOf(Direction.EN_TO_VI))
            t.prepare(setOf(Direction.VI_TO_EN))
            delay(900)
            assertEquals(TranslatorStatus.Ready, t.status.value)
            assertEquals(1, loads[0])
            // Nothing wanted any more: freed once the grace period is over.
            t.release(setOf(Direction.VI_TO_EN))
            assertEquals(TranslatorStatus.Ready, t.status.value)
            t.awaitStatus(TranslatorStatus.NotPrepared, timeoutMs = 5_000)
            // translate() loads on demand.
            assertTrue(t.translate(Direction.VI_TO_EN, "Xin chào.").text.isNotEmpty())
            assertEquals(2, loads[0])
            assertEquals(TranslatorStatus.Ready, t.status.value)
        } finally {
            t.close()
        }
    }

    @Test
    fun releasingEveryDirectionFreesAtOnceAndCloseAfterAPartialReleaseIsClean() = runBlocking {
        val tok = requireModel()
        val uncaught = mutableListOf<Throwable>()
        val previous = Thread.getDefaultUncaughtExceptionHandler()
        Thread.setDefaultUncaughtExceptionHandler { _, e -> synchronized(uncaught) { uncaught += e } }
        try {
            val loads = IntArray(1)
            val t = translator(tok, keepMs = 60_000, loads = loads)
            t.prepare(Direction.entries.toSet())
            t.release(Direction.entries.toSet())
            t.awaitStatus(TranslatorStatus.NotPrepared, timeoutMs = 2_000)
            // DeviceCheck's pattern: a partial release, then close() at once (the release may run after the shutdown).
            t.prepare(setOf(Direction.EN_TO_VI))
            t.release(setOf(Direction.EN_TO_VI))
            t.close()
            t.awaitStatus(TranslatorStatus.NotPrepared, timeoutMs = 2_000)
            delay(100)
            assertEquals(emptyList<Throwable>(), synchronized(uncaught) { uncaught.toList() })
            assertEquals(2, loads[0])
        } finally {
            Thread.setDefaultUncaughtExceptionHandler(previous)
        }
    }
}
