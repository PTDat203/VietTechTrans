package vn.viettechtrans.app.mt

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Manifest schema 3.0 (docs/contracts/mt_package_v3.md §3): parsing, [MtPackageV3Validator] on a full sample and on
 * every rule it enforces, the shared [MtPackage] view and the schema dispatch of [CoreMtProvider.parse].
 */
class MtPackageV3Test {
    private val glossarySha = "5e08fe3fefe665d7732d91197ecaffad11166a0108650f562c4370d1540af472"

    /** A complete manifest as tools/mt/package_mt.py writes it (hashes of the small files are placeholders). */
    private val sample = """
        {
          "schema_version": "3.0",
          "package_id": "vtt-core9-a10-q4r-b16c",
          "package_version": "2.0.0",
          "created_at_utc": "2026-12-10T00:00:00+00:00",
          "model_role": "main_core",
          "architecture": "T5",
          "runtime": {"engine": "onnxruntime", "engine_version": "1.30.0", "execution_provider": "cpu",
                      "abis": ["arm64-v8a", "x86_64"], "opset": 17, "graph": "tools/mt/build_t5_onnx.py"},
          "quantization": {"method": "matmul_nbits", "bits": 4, "block_size": 16, "accuracy_level": 4},
          "input_normalization": "phase01_nfc_whitespace_v1",
          "model": {"file": "model.onnx", "layers": 10, "heads": 12, "head_dim": 64, "d_model": 768, "vocab_size": 50048},
          "tokenizer": {"type": "t5_bpe_metaspace", "vocab": "tokenizer/vocab.txt", "merges": "tokenizer/merges.txt",
                        "charsmap": "tokenizer/charsmap.bin", "vocab_size": 50048, "pad_id": 0, "eos_id": 1, "unk_id": 2,
                        "fuse_unk": true,
                        "special_tokens": [{"id": 0, "content": "<pad>"}, {"id": 1, "content": "</s>"}, {"id": 2, "content": "<unk>"},
                                           {"id": 50000, "content": "<extra_id_47>"}, {"id": 50047, "content": "<extra_id_0>"}]},
          "generation": {"strategy": "greedy", "max_new_tokens": 391, "decoder_start_token_id": 0, "eos_token_id": 1, "pad_token_id": 0},
          "directions": {
            "en_to_vi": {"input_prefix": "en: ", "output_prefix": "vi:", "model": "model.onnx", "golden_file": "golden.jsonl"},
            "vi_to_en": {"input_prefix": "vi: ", "output_prefix": "en:", "model": "model.onnx", "golden_file": "golden.jsonl"}
          },
          "input_length_policy": {"max_input_tokens": 605, "on_exceed": "split_sentences"},
          "glossary": {"file": "glossary.json", "version": 50, "revision": "r02", "complete": false, "entries": 3105,
                       "sha256": "$glossarySha"},
          "source": {"core": "9th core", "commit": "acd86f5", "run_id": "a10-10-20261207-001", "candidate": "A-10-10"},
          "quality": {"core_reports": {"validation": {"en_to_vi": {"chrF++": 57.0164, "BLEU": 32.99}}}, "exported": null},
          "files": [
            {"path": "LICENSE_NOTES.md", "bytes": 1499, "sha256": "${"1".repeat(64)}"},
            {"path": "model.onnx", "bytes": 251903467, "sha256": "bcd66b0f2b9728594d5706bfd20d0f445e8812ebb1e86c2bbdcf0a9d5bf45c83"},
            {"path": "tokenizer/vocab.txt", "bytes": 465227, "sha256": "${"2".repeat(64)}"},
            {"path": "tokenizer/merges.txt", "bytes": 1012763, "sha256": "${"3".repeat(64)}"},
            {"path": "tokenizer/charsmap.bin", "bytes": 237561, "sha256": "${"4".repeat(64)}"},
            {"path": "golden.jsonl", "bytes": 20000, "sha256": "${"5".repeat(64)}"},
            {"path": "glossary.json", "bytes": 701796, "sha256": "$glossarySha"}
          ],
          "core_refs": [{"path": "Core/local_experiments/9th core/jobs/phase03/a10-10-20261207-001/handoff/phase04-handoff.json",
                         "sha256": "88fe083bb492393468d7c6ab80b161239b9d53d81d263ad6a28cafc83bfca6a2", "source": "working tree"}],
          "license_notes": "LICENSE_NOTES.md"
        }
    """.trimIndent()

    private val manifest by lazy { MtPackageManifestV3.parse(sample) }

    private fun allPresent(m: MtPackageManifestV3): (String) -> Boolean {
        val listed = m.files.map { it.path }.toSet()
        return { path -> path in listed }
    }

    private fun problems(m: MtPackageManifestV3) = MtPackageV3Validator.validate(m, allPresent(m))

    /** [m] must be rejected with exactly one problem, which mentions [key]. */
    private fun assertRejected(key: String, m: MtPackageManifestV3) {
        val p = problems(m)
        assertEquals("$key: $p", 1, p.size)
        assertTrue("$key not in $p", key in p.single())
    }

    @Test
    fun sampleParsesAndIsValid() {
        val m = manifest
        assertEquals("3.0", m.schemaVersion)
        assertEquals(MtPackageManifestV3.Model("model.onnx", 10, 12, 64, 768, 50048), m.model)
        assertEquals(5, m.tokenizer.specialTokens.size)
        assertEquals(true, m.tokenizer.fuseUnk)
        assertEquals(MtPackageManifestV3.Generation("greedy", 391, 0, 1, 0), m.generation)
        assertEquals("en: ", m.directions.getValue("en_to_vi").inputPrefix)
        assertEquals("en:", m.directions.getValue("vi_to_en").outputPrefix)
        assertEquals(605, m.inputLengthPolicy.maxInputTokens)
        assertEquals(3105, m.glossary?.entries)
        assertEquals(emptyList<String>(), problems(m))
    }

    /** The view TurnRunner, RuleCaseRunner, SettingsScreen and DeviceCheck use for both schemas. */
    @Test
    fun sharedPackageView() {
        val p: MtPackage = manifest
        assertEquals("vtt-core9-a10-q4r-b16c", p.packageId)
        assertEquals("2.0.0", p.packageVersion)
        assertEquals(setOf("en_to_vi", "vi_to_en"), p.directions.keys)
        assertEquals(setOf("model.onnx"), p.directions.values.map { it.model }.toSet())
        assertEquals(setOf("golden.jsonl"), p.directions.values.map { it.goldenFile }.toSet())
        val modelSha = p.directions["en_to_vi"]?.let { s -> p.files.firstOrNull { it.path == s.model }?.sha256 }
        assertEquals("bcd66b0f2b9728594d5706bfd20d0f445e8812ebb1e86c2bbdcf0a9d5bf45c83", modelSha)

        val v2: MtPackage = MtPackageManifest.parse(v2Example)
        assertEquals("en_to_vi/model.onnx", v2.directions.getValue("en_to_vi").model)
        assertEquals("vi_to_en/golden.jsonl", v2.directions.getValue("vi_to_en").goldenFile)
    }

    @Test
    fun schemaMajor() {
        assertEquals(3, MtPackage.schemaMajor(sample))
        assertEquals(2, MtPackage.schemaMajor(v2Example))
        assertEquals(12, MtPackage.schemaMajor("""{"schema_version": "12.1"}"""))
        assertNull(MtPackage.schemaMajor("""{"schema_version": 3}"""))
        assertNull(MtPackage.schemaMajor("""{"schema_version": "v3"}"""))
        assertNull(MtPackage.schemaMajor("""{"package_id": "x"}"""))
        assertNull(MtPackage.schemaMajor("[1, 2]"))
        assertNull(MtPackage.schemaMajor("{not json"))
    }

    /** CoreMtProvider.open picks the parser by the schema major: 3 -> T5 package, 2 -> Marian package, else invalid. */
    @Test
    fun providerDispatchesOnTheSchemaMajor() {
        val (v3, p3) = CoreMtProvider.parse(sample) { true }
        assertTrue(v3 is MtPackageManifestV3)
        assertEquals(emptyList<String>(), p3)

        val (v2, p2) = CoreMtProvider.parse(v2Example) { true }
        assertTrue(v2 is MtPackageManifest)
        assertEquals(emptyList<String>(), p2)

        val (missing, pMissing) = CoreMtProvider.parse(sample) { it != "model.onnx" }
        assertTrue(missing is MtPackageManifestV3)
        assertEquals(listOf("thiếu file trong assets/mt: model.onnx"), pMissing)

        for (text in listOf(sample.replace("\"schema_version\": \"3.0\"", "\"schema_version\": \"4.0\""), "{}", "{broken", sample.replace("\"package_id\"", "\"package_idx\""))) {
            val (m, p) = CoreMtProvider.parse(text) { true }
            assertNull(text.take(40), m)
            assertEquals(1, p.size)
            assertTrue(p.single(), "schema_version" in p.single() || "sai định dạng" in p.single())
        }
    }

    @Test
    fun unknownOptionalFieldsAreIgnoredAndOptionalBlocksMayBeAbsent() {
        val m = MtPackageManifestV3.parse(sample.replaceFirst("{", "{\n  \"future_field\": {\"x\": 1},"))
        assertEquals(emptyList<String>(), problems(m))
        val bare = MtPackageManifestV3.parse(
            sample.replace(Regex(""""glossary": \{[^}]*\},"""), "").replace(Regex(""""source": \{[^}]*\},"""), ""),
        )
        assertNull(bare.glossary)
        assertNull(bare.source)
        assertEquals(emptyList<String>(), problems(bare))
    }

    @Test
    fun missingRequiredFieldFailsParsing() {
        for (field in listOf("\"package_id\"", "\"max_new_tokens\"", "\"output_prefix\"", "\"charsmap\"", "\"fuse_unk\"")) {
            val broken = sample.replaceFirst(field, field.dropLast(1) + "_x\"")
            assertThrows(field, IllegalArgumentException::class.java) { MtPackageManifestV3.parse(broken) }
        }
    }

    @Test
    fun packageFieldsAreChecked() {
        val m = manifest
        assertRejected("schema_version", m.copy(schemaVersion = "2.0"))
        assertRejected("package_id", m.copy(packageId = "-bad id"))
        assertRejected("package_version", m.copy(packageVersion = "2.0"))
        assertRejected("created_at_utc", m.copy(createdAtUtc = "2026-12-10T00:00:00Z"))
        assertRejected("model_role", m.copy(modelRole = "fallback"))
        assertRejected("architecture", m.copy(architecture = "MarianMT"))
        assertRejected("runtime.engine", m.copy(runtime = m.runtime.copy(engine = "tflite")))
        assertRejected("execution_provider", m.copy(runtime = m.runtime.copy(executionProvider = "nnapi")))
        assertRejected("runtime.abis", m.copy(runtime = m.runtime.copy(abis = listOf("armeabi-v7a"))))
        assertRejected("runtime.abis", m.copy(runtime = m.runtime.copy(abis = emptyList())))
        assertRejected("input_normalization", m.copy(inputNormalization = "nfkc"))
    }

    @Test
    fun modelTokenizerAndGenerationAreChecked() {
        val m = manifest
        val t = m.tokenizer
        val g = m.generation
        assertRejected("model:", m.copy(model = m.model.copy(layers = 0)))
        assertRejected("model:", m.copy(model = m.model.copy(headDim = -64)))
        assertRejected("tokenizer.type", m.copy(tokenizer = t.copy(type = "marian_sentencepiece_unigram")))
        // An id outside the vocabulary is also outside the special tokens' check.
        assertTrue(problems(m.copy(tokenizer = t.copy(unkId = 50048))).any { "unk_id" in it && "ngoài vocab" in it })
        assertRejected("special_tokens", m.copy(tokenizer = t.copy(specialTokens = t.specialTokens.filter { it.id != 1 })))
        assertRejected("special_tokens", m.copy(tokenizer = t.copy(specialTokens = t.specialTokens + MtPackageManifestV3.SpecialToken(50048, "<x>"))))
        assertRejected("id trùng", m.copy(tokenizer = t.copy(specialTokens = t.specialTokens + MtPackageManifestV3.SpecialToken(2, "<unk2>"))))
        // The graph has fewer rows than the tokenizer: ids must exist for both.
        assertTrue(problems(m.copy(model = m.model.copy(vocabSize = 40000))).any { "special_tokens" in it })
        assertRejected("generation.strategy", m.copy(generation = g.copy(strategy = "beam_search")))
        assertRejected("max_new_tokens", m.copy(generation = g.copy(maxNewTokens = 0)))
        assertRejected("generation:", m.copy(generation = g.copy(decoderStartTokenId = -1)))
        assertRejected("eos_token_id", m.copy(generation = g.copy(eosTokenId = 2)))
    }

    @Test
    fun directionsAndInputPolicyAreChecked() {
        val m = manifest
        val en = m.directions.getValue("en_to_vi")
        assertRejected("directions", m.copy(directions = m.directions - "vi_to_en"))
        assertRejected("directions", m.copy(directions = m.directions + ("en_to_fr" to en)))
        // Core's prefixes are "en: " / "vi: " with one space, and the output prefix has none.
        assertRejected("input_prefix", m.copy(directions = m.directions + ("en_to_vi" to en.copy(inputPrefix = "en:"))))
        assertRejected("input_prefix", m.copy(directions = m.directions + ("en_to_vi" to en.copy(inputPrefix = ">>vie<<"))))
        assertRejected("output_prefix", m.copy(directions = m.directions + ("en_to_vi" to en.copy(outputPrefix = "vi: "))))
        assertRejected("một mô hình", m.copy(directions = m.directions + ("en_to_vi" to en.copy(model = "golden.jsonl"))))
        assertRejected("max_input_tokens", m.copy(inputLengthPolicy = m.inputLengthPolicy.copy(maxInputTokens = 0)))
        assertRejected("on_exceed", m.copy(inputLengthPolicy = m.inputLengthPolicy.copy(onExceed = "truncate")))
    }

    @Test
    fun filesAreChecked() {
        val m = manifest
        val files = m.files
        fun withFile(i: Int, f: MtPackageManifest.FileEntry) = m.copy(files = files.toMutableList().also { it[i] = f })
        assertRejected("path không an toàn", m.copy(files = files + files[0].copy(path = "../x")))
        assertRejected("bytes", withFile(2, files[2].copy(bytes = 0)))
        assertRejected("sha256", withFile(2, files[2].copy(sha256 = "ABC")))
        assertRejected("path trùng", m.copy(files = files + files[2]))
        assertEquals(
            listOf("thiếu file trong assets/mt: golden.jsonl"),
            MtPackageV3Validator.validate(m) { it != "golden.jsonl" },
        )
        // Every file the package refers to must be listed: model, tokenizer files, golden, glossary, licence notes.
        for (path in listOf("model.onnx", "tokenizer/vocab.txt", "tokenizer/merges.txt", "tokenizer/charsmap.bin", "golden.jsonl", "glossary.json", "LICENSE_NOTES.md")) {
            val p = problems(m.copy(files = files.filter { it.path != path }))
            assertEquals(path, listOf("file được tham chiếu nhưng không có trong files[]: $path"), p)
        }
        assertRejected("core_refs", m.copy(coreRefs = m.coreRefs.map { it.copy(sha256 = "x") }))
    }

    @Test
    fun glossaryIsChecked() {
        val m = manifest
        val gl = requireNotNull(m.glossary)
        // The bundle is copied byte for byte: its hash is the listed file's hash.
        assertRejected("glossary.sha256 khác", m.copy(glossary = gl.copy(sha256 = "6".repeat(64))))
        assertTrue(problems(m.copy(glossary = gl.copy(sha256 = "short"))).any { "glossary.sha256 phải là 64" in it })
        assertRejected("glossary.entries", m.copy(glossary = gl.copy(entries = -1)))
        assertRejected("files[]: other.json", m.copy(glossary = gl.copy(file = "other.json")))
    }

    @Test
    fun safePathsMatchV2() {
        assertTrue(MtPackageValidator.isSafeRelativePath("tokenizer/vocab.txt"))
        for (bad in listOf("", "/abs", "../x", "a/../b", "a\\b", "a//b", "./a")) {
            assertTrue(bad, !MtPackageValidator.isSafeRelativePath(bad))
        }
    }

    private val v2Example: String by lazy {
        val stream = requireNotNull(javaClass.classLoader?.getResourceAsStream("mt_package_v2.example.json")) {
            "mt_package_v2.example.json missing"
        }
        stream.use { it.readBytes().decodeToString() }
    }
}
