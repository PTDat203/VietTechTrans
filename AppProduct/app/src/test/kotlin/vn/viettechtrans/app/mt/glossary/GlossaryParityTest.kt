package vn.viettechtrans.app.mt.glossary

import java.io.File
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import vn.viettechtrans.app.mt.Lang

/**
 * The Kotlin matcher must return what Core's `core9.phase03.lookup.lookup` returned for every fixture text
 * (tools/mt/glossary_fixtures.py: old validation references in both languages, Student v1 outputs, synthetic
 * sentences around the bundle's terms and corner cases): same spans, terms, entry languages and order. Core's
 * offsets are code point indices; they are converted to UTF-16 and must give the same substring.
 * The fixtures are not in git (.cache), so the test is skipped on a clean clone.
 */
class GlossaryParityTest {
    private val dir = File("../.cache/mt/fixtures")
    private val bundleFile = File(dir, "glossary.json")
    private val rowsFile = File(dir, "glossary_lookup.jsonl")

    private fun requireFixtures() = assumeTrue(
        "glossary fixtures missing: run python -I tools/mt/glossary_fixtures.py",
        bundleFile.isFile && rowsFile.isFile,
    )

    private val glossary: Glossary by lazy { Glossary.parse(bundleFile.readText(Charsets.UTF_8)) }

    /** split('\n'), not readLines(): texts may hold U+2028 or U+0085, which JSON keeps unescaped. */
    private val rows: List<JsonObject> by lazy {
        rowsFile.readText(Charsets.UTF_8).split('\n').filter { it.isNotBlank() }.map { Json.parseToJsonElement(it).jsonObject }
    }

    private data class Found(val start: Int, val end: Int, val substring: String, val term: String, val language: String)

    private fun JsonObject.str(key: String) = getValue(key).jsonPrimitive.content

    @Test
    fun everyFixtureTextMatchesCoreLookup() {
        requireFixtures()
        val mismatches = mutableListOf<String>()
        var matches = 0
        var badFixture = 0
        for (row in rows) {
            val text = row.str("text")
            val language = if (row.str("language") == "en") Lang.EN else Lang.VI
            val g = row["entries"]?.let { Glossary.of(Json.decodeFromJsonElement(ListSerializer(GlossaryEntry.serializer()), it)) } ?: glossary
            val expected = row.getValue("matches").jsonArray.map { element ->
                val m = element.jsonObject
                val start = text.offsetByCodePoints(0, m.getValue("start").jsonPrimitive.int)
                val end = text.offsetByCodePoints(0, m.getValue("end").jsonPrimitive.int)
                if (text.substring(start, end) != m.str("substring")) badFixture++
                Found(start, end, m.str("substring"), m.str("term"), m.str("entry_language"))
            }
            val actual = g.lookup(text, language).map { Found(it.start, it.end, text.substring(it.start, it.end), it.entry.term, it.entry.language) }
            matches += expected.size
            if (actual != expected) {
                mismatches += "${row.str("source")} [${language.code}] ${JsonPrimitive(text.take(100))}\n" +
                    "    core: $expected\n    app:  $actual"
            }
        }
        println("GlossaryParityTest: ${rows.size} texts, $matches Core matches, ${mismatches.size} texts differ")
        assertEquals("fixture substrings that do not convert to UTF-16 offsets", 0, badFixture)
        assertTrue("fixture is too small: ${rows.size} rows", rows.size >= 1_000)
        assertEquals(
            "${mismatches.size}/${rows.size} texts differ from Core lookup:\n" + mismatches.take(10).joinToString("\n"),
            0,
            mismatches.size,
        )
    }

    @Test
    fun bundleIsTheCore9HandoffGlossary() {
        requireFixtures()
        assertEquals(50, glossary.version)
        assertEquals("r02", glossary.revision)
        assertEquals("v50/r02", glossary.label)
        assertEquals(false, glossary.complete)
        assertEquals(3105, glossary.entries.size)
        assertEquals(1687, glossary.entries.count { it.language == "en" })
        assertEquals(1418, glossary.entries.count { it.language == "vi" })
        assertTrue(glossary.entries.all { it.definitionVi.isNotBlank() && it.translation.isNotBlank() })
    }

    /** The app looks up every translation (up to the R02 limit of 500 characters) before showing it. */
    @Test
    fun lookupOfA500CharacterTranslationTakesAFewMilliseconds() {
        requireFixtures()
        val json = bundleFile.readText(Charsets.UTF_8)
        var load = System.nanoTime()
        Glossary.parse(json)
        val coldMs = (System.nanoTime() - load) / 1e6
        load = System.nanoTime()
        val fresh = Glossary.parse(json)
        val warmMs = (System.nanoTime() - load) / 1e6
        val texts = rows.filter { it.str("source") == "synthetic:long" }.map { it.str("text") to if (it.str("language") == "en") Lang.EN else Lang.VI }
        assertTrue("no long texts in the fixture", texts.isNotEmpty())
        repeat(20) { for ((t, l) in texts) fresh.lookup(t, l) } // JIT warm-up
        val perText = texts.map { (t, l) ->
            val t0 = System.nanoTime()
            repeat(10) { fresh.lookup(t, l) }
            (System.nanoTime() - t0) / 10 / 1e6
        }.sorted()
        val median = perText[perText.size / 2]
        println(
            "Glossary: parse+index %.1f ms (first), %.1f ms (again); lookup of %d texts of %d-%d chars: median %.3f ms, max %.3f ms".format(
                coldMs, warmMs, texts.size, texts.minOf { it.first.length }, texts.maxOf { it.first.length }, median, perText.last(),
            ),
        )
        assertTrue("median lookup $median ms", median < 10.0)
    }
}
