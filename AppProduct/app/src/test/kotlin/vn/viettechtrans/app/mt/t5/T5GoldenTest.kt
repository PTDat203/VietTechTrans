package vn.viettechtrans.app.mt.t5

import java.io.File
import java.security.MessageDigest
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import vn.viettechtrans.app.mt.MtPackageV3Validator
import vn.viettechtrans.app.mt.rules.TextRules
import vn.viettechtrans.app.mt.t5.T5PackageFixtures.bool
import vn.viettechtrans.app.mt.t5.T5PackageFixtures.ints
import vn.viettechtrans.app.mt.t5.T5PackageFixtures.text

/**
 * Runs the packaged v3 graph with the desktop build of the same ONNX Runtime: the Kotlin tokenizer + [T5Engine]
 * (segmentation, greedy decoding under the app cap, decoding, output-prefix removal) must reproduce golden.jsonl,
 * written by tools/mt/t5_ref.py `translate` on the same graph, id for id. On a phone the 4-bit kernels differ (ARM vs
 * x86), so a few golden sentences may differ there; golden.jsonl ships in the package for that check (DeviceCheck).
 * Skipped unless src/main/assets/mt is a v3 package.
 */
class T5GoldenTest {
    /** The package passes [MtPackageV3Validator] and every file has the size and SHA-256 its manifest lists. */
    @Test
    fun packageIsValidAndMatchesItsManifest() {
        T5PackageFixtures.requirePackage()
        val m = T5PackageFixtures.manifest
        val dir = T5PackageFixtures.assetsDir
        assertEquals(emptyList<String>(), MtPackageV3Validator.validate(m) { File(dir, it).isFile })
        for (f in m.files) {
            val file = File(dir, f.path)
            assertEquals(f.path, f.bytes, file.length())
            val digest = MessageDigest.getInstance("SHA-256")
            file.inputStream().use { input ->
                val chunk = ByteArray(1 shl 20)
                while (true) {
                    val n = input.read(chunk)
                    if (n < 0) break
                    digest.update(chunk, 0, n)
                }
            }
            assertEquals(f.path, f.sha256, digest.digest().joinToString("") { "%02x".format(it) })
        }
    }

    @Test
    fun goldenRowsMatchIdForId() {
        T5PackageFixtures.requirePackage()
        val m = T5PackageFixtures.manifest
        val params = GreedyParams.of(m.generation)
        val rows = T5PackageFixtures.golden()
        assertEquals(m.directions.keys, rows.map { text(it, "direction") }.toSet())
        val failures = mutableListOf<String>()
        T5PackageFixtures.engine().use { engine ->
            for (row in rows) {
                val direction = text(row, "direction")
                val spec = m.directions.getValue(direction)
                val source = text(row, "source")
                val label = "$direction \"$source\""
                val r = engine.translate(source, spec.inputPrefix, spec.outputPrefix.removeSuffix(":"))
                if (r.segments != 1) {
                    failures += "$label: ${r.segments} segments"
                    continue
                }
                val src = r.sourceIds.single()
                if (!ints(row, "input_ids").contentEquals(src)) failures += "$label: input_ids ${ints(row, "input_ids").toList()} != ${src.toList()}"
                if (!ints(row, "output_ids").contentEquals(r.outputIds.single())) {
                    failures += "$label: output_ids\n  golden ${ints(row, "output_ids").toList()}\n  kotlin ${r.outputIds.single().toList()}"
                }
                // R10 flags (t5_ref.py translate: eos_found, unfinished = not eos_found, cap_hit).
                val eos = if ("eos_found" in row) bool(row, "eos_found") else m.generation.eosTokenId in ints(row, "output_ids")
                if (eos != r.eosFound.single()) failures += "$label: eos_found $eos != ${r.eosFound.single()}"
                if (eos == r.unfinished) failures += "$label: unfinished ${r.unfinished} with eos_found $eos"
                row["unfinished"]?.let { if (it.jsonPrimitive.content.toBoolean() != r.unfinished) failures += "$label: unfinished $it != ${r.unfinished}" }
                row["cap_hit"]?.let { if (it.jsonPrimitive.content.toBoolean() != r.capHit.single()) failures += "$label: cap_hit $it != ${r.capHit.single()}" }
                row["max_new_tokens"]?.let { cap ->
                    if (cap.jsonPrimitive.content.toInt() != params.maxNewTokensFor(src.size)) failures += "$label: max_new_tokens $cap != ${params.maxNewTokensFor(src.size)}"
                }
                // Core's output B: decoded, "vi:"/"en:" removed, before the app's repeat cleanup ("text" may still have the prefix).
                val expected = row["prediction"]?.jsonPrimitive?.content
                    ?: row["text"]?.jsonPrimitive?.content?.let { removeOutputPrefix(it, spec.outputPrefix.removeSuffix(":")) }
                if (expected != null && expected != r.rawText) failures += "$label: text \"$expected\" != \"${r.rawText}\""
            }
        }
        println("T5GoldenTest: ${rows.size - failures.size}/${rows.size} golden rows equal")
        assertEquals("${failures.size} golden mismatches\n" + failures.joinToString("\n"), 0, failures.size)
    }

    /** R09 on the packaged engine: the golden sources repeated are split into segments that each fit, nothing lost. */
    @Test
    fun overlongInputIsSplitWithoutLoss() {
        T5PackageFixtures.requirePackage()
        val m = T5PackageFixtures.manifest
        T5PackageFixtures.engine().use { engine ->
            assertEquals(minOf(m.inputLengthPolicy.maxInputTokens, TextRules.MAX_SOURCE_IDS), engine.maxInputTokens)
            for ((direction, spec) in m.directions) {
                val base = T5PackageFixtures.golden().filter { text(it, "direction") == direction }.joinToString(" ") { text(it, "source") }
                var long = base
                while (engine.tokenizer.encode(spec.inputPrefix + long).size <= 2 * engine.maxInputTokens) long = "$long $base"
                val segments = engine.segment(long, spec.inputPrefix)
                assertTrue(direction, segments.size > 1)
                assertTrue(direction, segments.all { engine.tokenizer.encode(spec.inputPrefix + it).size <= engine.maxInputTokens })
                assertEquals(direction, long.split(Regex("\\s+")).filter { it.isNotEmpty() }, segments.flatMap { it.split(" ") })
            }
        }
    }
}
