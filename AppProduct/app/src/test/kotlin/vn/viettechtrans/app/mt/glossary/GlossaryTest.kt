package vn.viettechtrans.app.mt.glossary

import java.text.Normalizer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Test
import vn.viettechtrans.app.mt.Lang

/**
 * The matcher on small synthetic glossaries. Every expected result here was checked against Core's own
 * `core9.phase03.lookup.lookup`; GlossaryParityTest compares the two over the real bundle.
 */
class GlossaryTest {
    private fun entry(term: String, language: String = "en") =
        GlossaryEntry(language = language, term = term, translation = "T($term)", definitionEn = "def", definitionVi = "định nghĩa")

    private fun glossary(vararg terms: String, language: String = "en") = Glossary.of(terms.map { entry(it, language) })

    /** (substring of the text, entry term) of each match, in the order returned. */
    private fun found(g: Glossary, text: String, language: Lang = Lang.EN) =
        g.lookup(text, language).map { text.substring(it.start, it.end) to it.entry.term }

    @Test
    fun termNeedsNonWordNeighbours() {
        val g = glossary("API", "C++", "C#", "C", "retry limit", "word")
        assertEquals(listOf("API" to "API"), found(g, "(API)"))
        // Letters, digits (also ² and a non-BMP bold letter), "_", "+" and "#" next to a term block it.
        assertEquals(emptyList<Pair<String, String>>(), found(g, "APIs API_KEY xAPI API2 API++ #API API² 𝐀API"))
        assertEquals(List(3) { "API" to "API" }, found(g, "API-based, API/API."))
        // Core's own case: "C" is not inside "C++", "C++17" or "PC#".
        assertEquals(listOf("C++" to "C++", "C#" to "C#", "C" to "C"), found(g, "C++ C# C C++17 PC#"))
    }

    @Test
    fun longestTermWinsAndOverlapsAreDropped() {
        val g = glossary("API", "API gateway", "gateway", "access request", "request ID")
        assertEquals(
            listOf("API gateway" to "API gateway", "API" to "API", "access request" to "access request"),
            found(g, "Check the API gateway, the API and the access request ID."),
        )
    }

    @Test
    fun equalLengthOverlapKeepsTheEarlierAndEqualSpansTheSmallerTerm() {
        assertEquals(listOf("a b" to "a b"), found(glossary("a b", "b c"), "a b c"))
        // Same span: Python compares the terms by code point, so "Data base" < "data base".
        assertEquals(listOf("DATA BASE" to "Data base"), found(glossary("data base", "Data base"), "DATA BASE"))
    }

    @Test
    fun caseIsFoldedLikePythonCasefold() {
        val vi = glossary("bảng điều khiển", language = "vi")
        assertEquals(listOf("BẢNG ĐIỀU KHIỂN" to "bảng điều khiển"), found(vi, "BẢNG ĐIỀU KHIỂN mới", Lang.VI))
        // Full case folding: ß → ss and the ligature ﬁ → fi match; İ folds to i + U+0307, which does not.
        val en = glossary("strasse", "firewall rule", "internet")
        assertEquals(
            listOf("Straße" to "strasse", "ﬁrewall rule" to "firewall rule", "INTERNET" to "internet"),
            found(en, "Straße, ﬁrewall rule, İnternet, INTERNET"),
        )
    }

    @Test
    fun decomposedTextMatchesAndKeepsItsOwnOffsets() {
        val text = Normalizer.normalize("Mở cửa sổ.", Normalizer.Form.NFD)
        val matches = glossary("cửa sổ", "cửa", language = "vi").lookup(text, Lang.VI)
        assertEquals(1, matches.size)
        assertEquals(Normalizer.normalize("cửa sổ", Normalizer.Form.NFD), text.substring(matches[0].start, matches[0].end))
        assertEquals("cửa sổ", matches[0].entry.term)
    }

    @Test
    fun whitespaceRunsMatchOneSpaceButOtherSeparatorsDoNot() {
        assertEquals(listOf("data \t\n base" to "data base"), found(glossary("data base"), "data \t\n base, data​base"))
    }

    @Test
    fun offsetsAreUtf16IndicesIntoTheText() {
        val g = glossary("API")
        // Core reports code point offsets (2, 5); the app's are UTF-16 (3, 6): the same substring.
        val m = g.lookup("🔥 API", Lang.EN).single()
        assertEquals(3, m.start)
        assertEquals(6, m.end)
        assertEquals(listOf("API" to "API"), found(g, "👍🏽API"))
        // A combining mark after the term belongs to its last letter's cluster, so it is inside the span.
        assertEquals(listOf("word́" to "word"), found(glossary("word"), "word́ x"))
        // Lone surrogates are neither letters nor marks, as in Python (Core: spans (1, 4) and (8, 11)).
        assertEquals(listOf(1 to 4, 8 to 11), g.lookup("\uD800API \uDC00x API\uD800", Lang.EN).map { it.start to it.end })
    }

    @Test
    fun onlyEntriesOfTheRequestedLanguageMatchInReadingOrder() {
        val g = Glossary.of(listOf(entry("email"), entry("thư điện tử", "vi"), entry("dashboard"), entry("API")))
        assertEquals(listOf("thư điện tử" to "thư điện tử"), found(g, "email và thư điện tử", Lang.VI))
        assertEquals(listOf("email" to "email"), found(g, "email và thư điện tử", Lang.EN))
        assertEquals(
            listOf("API" to "API", "dashboard" to "dashboard", "API" to "API"),
            found(g, "API and dashboard and API"),
        )
    }

    @Test
    fun termsFoundListsEachEntryOnceUpToTheLimit() {
        val g = Glossary.of(listOf(entry("API"), entry("dashboard"), entry("gateway")), version = 50, revision = "r02")
        val terms = g.termsFound("API, dashboard, API and gateway", Lang.EN, max = 2)!!
        assertEquals(listOf("API", "dashboard"), terms.entries.map { it.term })
        assertEquals(1, terms.more)
        assertEquals("v50/r02", terms.glossaryLabel)
        assertEquals(false, terms.complete)
        assertNull(g.termsFound("nothing to see", Lang.EN, max = 6))
        assertNull(g.termsFound("API", Lang.VI, max = 6))
    }

    @Test
    fun termsFoundOverSeveralOutputsNeverMatchesAcrossThem() {
        // Two lines of a picture, translated by two model calls: "Account" / "Status: Active".
        val g = Glossary.of(listOf(entry("account status"), entry("status"), entry("API")), version = 50, revision = "r02")
        // On the joined text Core's matcher folds the line break into a space and takes the longer term.
        assertEquals(listOf("account status"), g.termsFound("Account\nStatus: Active", Lang.EN, max = 6)!!.entries.map { it.term })
        assertEquals(listOf("status"), g.termsFound("Account\nStatus: Active".split('\n'), Lang.EN, max = 6)!!.entries.map { it.term })
        // Entries in the order of the outputs, each once, and the limit over all of them.
        val terms = g.termsFound(listOf("status API", "API status", "account status"), Lang.EN, max = 2)!!
        assertEquals(listOf("status", "API"), terms.entries.map { it.term })
        assertEquals(1, terms.more)
        assertNull(g.termsFound(listOf("", "nothing"), Lang.EN, max = 6))
    }

    @Test
    fun parseReadsTheBundleAndIgnoresUnknownKeys() {
        val g = Glossary.parse(bundle())
        assertEquals(50, g.version)
        assertEquals("r02", g.revision)
        assertEquals(false, g.complete)
        assertEquals("v50/r02", g.label)
        assertEquals(listOf("dashboard", "bảng điều khiển"), g.entries.map { it.term })
        assertEquals("Màn hình tóm tắt trạng thái hệ thống", g.entries[0].definitionVi)
        assertEquals("v50", Glossary.parse(bundle(refs = "")).label)
    }

    @Test
    fun parseRejectsWhatIsNotACoreBundle() {
        for (bad in listOf(
            bundle(schema = 2),
            bundle(kind = "phase03-lookup-report"),
            bundle(entries = ""),
            bundle(entries = entryJson("   ", "en")),
            bundle(entries = entryJson("dashboard", "fr")),
            """{"schema_version": 1, "kind": "phase03-glossary-bundle", "version": 50, "complete": false}""",
            "{",
            "",
        )) {
            assertThrows(bad.take(60), IllegalArgumentException::class.java) { Glossary.parse(bad) }
        }
    }

    private fun entryJson(term: String, language: String) =
        """{"definition_en":"Screen summarizing system information","definition_vi":"Màn hình tóm tắt trạng thái hệ thống",
            "groups":["it_communication"],"language":"$language","term":"$term","translation":"x"}"""

    private fun bundle(
        schema: Int = 1,
        kind: String = "phase03-glossary-bundle",
        entries: String = entryJson("dashboard", "en") + "," + entryJson("bảng điều khiển", "vi"),
        refs: String = """"package_ref":"data/glossary/dataset_ver_1/corrections/r02/package.json",
            "revision_binding":{"update_ref":"data/glossary/dataset_ver_1/updates/r02","schema_version":1},""",
    ) = """{"complete":false,"content_sha256":"e0","entries":[$entries],"excluded_keys":[["en","emergency exit"]],
        "kind":"$kind",$refs"runtime_verified":false,"schema_version":$schema,"version":50}"""
}
