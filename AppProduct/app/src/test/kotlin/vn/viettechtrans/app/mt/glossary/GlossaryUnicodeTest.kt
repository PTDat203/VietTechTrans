package vn.viettechtrans.app.mt.glossary

import java.io.File
import java.text.Normalizer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * [PyUnicode] and the JVM's NFC against the Python predicates Core's matcher uses, over every code point
 * (glossary_unicode.json from tools/mt/glossary_fixtures.py, Python 3.14 / Unicode 16.0):
 * `unicodedata.combining` and `str.isspace` must be identical; `str.isalnum`, `str.casefold` and NFC must be
 * identical for every character the running JVM knows. Characters it does not know yet (newer Unicode) are counted,
 * printed and allowed: that is the documented difference.
 */
class GlossaryUnicodeTest {
    private val file = File("../.cache/mt/fixtures/glossary_unicode.json")
    private val facts: JsonObject by lazy { Json.parseToJsonElement(file.readText(Charsets.UTF_8)).jsonObject }

    private fun requireFixture() = assumeTrue("glossary_unicode.json missing: run python -I tools/mt/glossary_fixtures.py", file.isFile)

    private val codePoints: List<Int> = (0..0x10FFFF).filter { it !in 0xD800..0xDFFF }

    private fun hex(cp: Int) = "U+%04X".format(cp)

    private fun set(key: String): BooleanArray {
        val marked = BooleanArray(0x110000)
        for (r in facts.getValue(key).jsonArray) {
            val (a, b) = r.jsonArray.map { it.jsonPrimitive.int }
            for (cp in a..b) marked[cp] = true
        }
        return marked
    }

    private fun map(key: String): Map<Int, List<Int>> =
        facts.getValue(key).jsonObject.entries.associate { (k, v) -> k.toInt() to v.jsonArray.map { it.jsonPrimitive.int } }

    /** Differences for characters this JVM defines fail; the others are the Unicode-version gap. */
    private fun check(name: String, differences: List<Int>, describe: (Int) -> String) {
        val known = differences.filter { Character.isDefined(it) }
        println(
            "$name: ${differences.size} differences from Python ${facts["python"]} (Unicode ${facts["unidata_version"]}), " +
                "${differences.size - known.size} of them for characters this JVM (Java ${System.getProperty("java.version")}) does not define",
        )
        assertEquals("$name differs for defined characters:\n" + known.take(20).joinToString("\n", transform = describe), 0, known.size)
    }

    @Test
    fun combiningClassTableIsPythons() {
        requireFixture()
        val python = set("combining_ranges")
        val differences = codePoints.filter { PyUnicode.isCombining(it) != python[it] }
        assertEquals(differences.take(20).joinToString { hex(it) }, 0, differences.size)
    }

    @Test
    fun whitespaceIsPythons() {
        requireFixture()
        val python = facts.getValue("whitespace").jsonArray.map { it.jsonPrimitive.int }.toSet()
        val differences = codePoints.filter { PyUnicode.isSpace(it) != (it in python) }
        assertEquals(differences.take(20).joinToString { hex(it) }, 0, differences.size)
    }

    @Test
    fun alnumIsPythonsForKnownCharacters() {
        requireFixture()
        val python = set("alnum_ranges")
        check("isalnum", codePoints.filter { PyUnicode.isAlnum(it) != python[it] }) { "${hex(it)} python=${python[it]}" }
    }

    @Test
    fun caseFoldIsPythonsForKnownCharacters() {
        requireFixture()
        val python = map("casefold")
        val out = IntList()
        fun fold(cp: Int): List<Int> {
            out.clear()
            PyUnicode.caseFold(cp, out)
            return List(out.size) { out[it] }
        }
        check("casefold", codePoints.filter { fold(it) != (python[it] ?: listOf(it)) }) { cp ->
            "${hex(cp)} python=${(python[cp] ?: listOf(cp)).map { hex(it) }} app=${fold(cp).map { hex(it) }}"
        }
    }

    @Test
    fun nfcOfEachCodePointIsPythonsForKnownCharacters() {
        requireFixture()
        val python = map("nfc")
        fun nfc(cp: Int): List<Int> = Normalizer.normalize(String(Character.toChars(cp)), Normalizer.Form.NFC).codePoints().toArray().toList()
        check("NFC", codePoints.filter { nfc(it) != (python[it] ?: listOf(it)) }) { cp ->
            "${hex(cp)} python=${(python[cp] ?: listOf(cp)).map { hex(it) }} app=${nfc(cp).map { hex(it) }}"
        }
    }
}
