package vn.viettechtrans.app.mt.t5

import java.io.File
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assume.assumeTrue
import vn.viettechtrans.app.mt.MtPackage
import vn.viettechtrans.app.mt.MtPackageManifestV3
import vn.viettechtrans.app.mt.MtPackageV3Validator

/**
 * The packaged v3 MT (app/src/main/assets/mt, built by tools/mt/package_mt.py) and the tokenizer fixtures
 * (.cache/mt/fixtures, tools/mt/t5_tokenizer_fixtures.py). Neither is in git: tests using them are skipped on a clean
 * clone, and the package tests are skipped while a v2 (Marian) package is installed. Unit tests run with the app module
 * as working directory. The environment variable VTT_MT_V3_DIR points the package tests at a staged package directory
 * instead, to check a package before it is copied into assets.
 */
object T5PackageFixtures {
    val assetsDir = System.getenv("VTT_MT_V3_DIR")?.takeIf { it.isNotBlank() }?.let(::File) ?: File("src/main/assets/mt")
    val fixturesDir = File("../.cache/mt/fixtures")
    private val tokenizerDir = File(fixturesDir, "t5_tokenizer")
    private val manifestFile = File(assetsDir, "manifest.json")

    /** src/main/assets/mt holds a schema 3 package. */
    val installed: Boolean by lazy {
        manifestFile.isFile && MtPackage.schemaMajor(manifestFile.readText()) == MtPackageV3Validator.SUPPORTED_MAJOR
    }

    val manifest: MtPackageManifestV3 by lazy { MtPackageManifestV3.parse(manifestFile.readText()) }

    fun requirePackage() = assumeTrue(
        "No MT package v3 in src/main/assets/mt or no .cache/mt/fixtures: run python -I tools/mt/package_mt.py",
        installed && fixturesDir.isDirectory,
    )

    fun read(path: String): ByteArray = File(assetsDir, path).readBytes()

    /** The packaged engine as T5Translator builds it, the model read from its file. */
    fun engine(threads: Int = 2, protectedRanges: (String) -> List<IntRange> = { emptyList() }): T5Engine =
        T5Engine.create(manifest, T5Engine.Model.File(File(assetsDir, manifest.model.file).absolutePath), ::read, threads, protectedRanges)

    /** The package's tokenizer, else the one exported with the parity fixtures (same function, same files), else null. */
    val tokenizer: T5Tokenizer? by lazy {
        when {
            installed -> T5Engine.tokenizer(manifest, ::read)
            File(tokenizerDir, "meta.json").isFile -> fixtureTokenizer()
            else -> null
        }
    }

    /** Rows of the package's golden.jsonl (one file for both directions, each row with its "direction"). */
    fun golden(): List<JsonObject> {
        val files = manifest.directions.values.map { it.goldenFile }.distinct()
        return files.flatMap { lines(File(assetsDir, it)) }
    }

    fun lines(file: File): List<JsonObject> =
        file.readLines(Charsets.UTF_8).filter { it.isNotBlank() }.map { Json.parseToJsonElement(it).jsonObject }

    fun ints(o: JsonObject, key: String): IntArray = o.getValue(key).jsonArray.map { it.jsonPrimitive.int }.toIntArray()

    fun text(o: JsonObject, key: String): String = o.getValue(key).jsonPrimitive.content

    fun bool(o: JsonObject, key: String): Boolean = o.getValue(key).jsonPrimitive.boolean

    /** tools/mt/t5_tokenizer_fixtures.py `export_tokenizer_files` output: the package's tokenizer files + meta.json. */
    private fun fixtureTokenizer(): T5Tokenizer {
        val meta = Json.parseToJsonElement(File(tokenizerDir, "meta.json").readText()).jsonObject
        val specials = meta.getValue("special_tokens").jsonArray.map {
            val o = it.jsonObject
            T5Tokenizer.SpecialToken(o.getValue("id").jsonPrimitive.int, o.getValue("content").jsonPrimitive.content)
        }
        return T5Tokenizer.load(
            vocab = File(tokenizerDir, "vocab.txt").readBytes(),
            merges = File(tokenizerDir, "merges.txt").readBytes(),
            charsmap = File(tokenizerDir, "charsmap.bin").readBytes(),
            specialTokens = specials,
            padId = meta.getValue("pad_id").jsonPrimitive.int,
            eosId = meta.getValue("eos_id").jsonPrimitive.int,
            unkId = meta.getValue("unk_id").jsonPrimitive.int,
            fuseUnk = meta.getValue("fuse_unk").jsonPrimitive.boolean,
        )
    }
}
