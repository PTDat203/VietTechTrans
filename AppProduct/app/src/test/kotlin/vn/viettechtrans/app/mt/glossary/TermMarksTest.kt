package vn.viettechtrans.app.mt.glossary

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import vn.viettechtrans.app.mt.Lang

/** DR-12: which matches are marked, per-line lookup with offsets into the whole translation, and the terms card split. */
class TermMarksTest {
    private fun e(term: String, language: String, translation: String = "T($term)") =
        GlossaryEntry(language = language, term = term, translation = translation, definitionEn = "def", definitionVi = "định nghĩa")

    private val router = e("bộ định tuyến", "vi", "router")
    private val folder = e("mục", "vi", "category")
    private val calendar = e("lịch", "vi", "calendar")
    private val file = e("tệp", "vi", "attachment")
    private val gps = e("GPS", "vi", "GPS")
    private val wifi = e("Wi-Fi", "vi", "Wi-Fi")
    private val checkIn = e("check-in", "vi", "check-in")
    private val server = e("server", "en", "máy chủ")
    private val ticket = e("ticket", "en", "vé")

    private val g = Glossary.of(listOf(router, folder, calendar, file, gps, wifi, checkIn, server, ticket), version = 50, revision = "r02")

    @Test
    fun coreCaveatsAndLowerCaseVietnameseWordsAreNotMarked() {
        assertEquals(Doubt.CORE_CAVEAT, TermDisplay.doubtOf(file))
        assertEquals(Doubt.CORE_CAVEAT, TermDisplay.doubtOf(ticket))
        assertEquals(Doubt.CORE_CAVEAT, TermDisplay.doubtOf(e("bản ghi", "vi")))
        assertEquals(Doubt.CORE_CAVEAT, TermDisplay.doubtOf(e("vé", "vi")))
        assertEquals(Doubt.CORE_CAVEAT, TermDisplay.doubtOf(e("resolution", "en")))
        assertEquals(Doubt.SYLLABLE, TermDisplay.doubtOf(folder))
        assertEquals(Doubt.SYLLABLE, TermDisplay.doubtOf(calendar))
        assertEquals(Doubt.SYLLABLE, TermDisplay.doubtOf(e("email", "vi")))
        // Capitals, a hyphen or a space: not a syllable of another Vietnamese word.
        for (sure in listOf(gps, wifi, checkIn, router)) assertNull(sure.term, TermDisplay.doubtOf(sure))
        // Two English words whose glossary meaning is a transport sense are listed, not marked (DR-12 §7.3).
        assertEquals(Doubt.NON_IT_SENSE, TermDisplay.doubtOf(e("platform", "en", "sân ga")))
        assertEquals(Doubt.NON_IT_SENSE, TermDisplay.doubtOf(e("transfer", "en", "chuyển tuyến")))
        // Other English one-word entries are marked (polysemy is shown through the definition, DR-12 §7.3).
        assertNull(TermDisplay.doubtOf(server))
        assertNull(TermDisplay.doubtOf(e("station", "en", "ga")))
        // Only the exact (language, term): longer entries that contain the word stay marked.
        assertNull(TermDisplay.doubtOf(e("platform number", "en", "số sân ga")))
        // The caveat is the bundle's own (language, term): the same word in the other language is not covered.
        assertNull(TermDisplay.doubtOf(e("tệp", "en")))
        assertFalse(TermDisplay.isLowerCaseWord(" "))
        assertTrue(TermDisplay.isLowerCaseWord("du\u0323")) // NFD "dụ" is one lower-case word after NFC
    }

    @Test
    fun marksEachLineOnItsOwnWithOffsetsIntoTheWholeText() {
        val text = "Mở thư mục lịch sử.\nVui lòng khởi động lại bộ định tuyến.\n\nBộ Định  Tuyến"
        val marks = g.marks(text, Lang.VI)
        assertEquals(listOf("mục", "lịch", "bộ định tuyến", "Bộ Định  Tuyến"), marks.map { text.substring(it.start, it.end) })
        assertEquals(listOf(Doubt.SYLLABLE, Doubt.SYLLABLE, null, null), marks.map { it.doubt })
        assertEquals(listOf(false, false, true, true), marks.map { it.marked })
        // Every mark is exactly what Core's matcher finds on its own line.
        var offset = 0
        val expected = text.split('\n').flatMap { line ->
            g.lookup(line, Lang.VI).map { (offset + it.start) to it.entry }.also { offset += line.length + 1 }
        }
        assertEquals(expected, marks.map { it.start to it.entry })
    }

    @Test
    fun noTermIsMatchedAcrossTwoLines() {
        val g2 = Glossary.of(listOf(e("định tuyến", "vi")))
        assertEquals(emptyList<TermMark>(), g2.marks("bộ định\ntuyến", Lang.VI))
        assertEquals(1, g2.marks("bộ định tuyến", Lang.VI).size)
    }

    @Test
    fun onlyEntriesOfTheTranslationLanguageMatch() {
        assertEquals(listOf("server"), g.marks("The server is down. Check the GPS.", Lang.EN).map { it.entry.term })
        assertEquals(emptyList<TermMark>(), g.marks("máy chủ server", Lang.VI).filter { it.entry.language == "en" })
    }

    @Test
    fun termsCardListsMarkedEntriesThenDoubtfulOnes() {
        val text = "Gửi tệp qua bộ định tuyến, rồi mở thư mục; bộ định tuyến và GPS."
        val terms = g.termsFound(g.marks(text, Lang.VI), max = 1)!!
        assertEquals(listOf(router), terms.entries)
        assertEquals(1, terms.more) // GPS
        assertEquals(listOf(DoubtfulTerm(file, Doubt.CORE_CAVEAT), DoubtfulTerm(folder, Doubt.SYLLABLE)), terms.doubtful)
        assertEquals("v50/r02", terms.glossaryLabel)
        assertFalse(terms.complete)
        // Only doubtful entries: the card still lists them; nothing found: no card.
        val onlyDoubtful = g.termsFound(g.marks("mở thư mục", Lang.VI), max = 6)!!
        assertEquals(emptyList<GlossaryEntry>(), onlyDoubtful.entries)
        assertEquals(listOf(folder), onlyDoubtful.doubtful.map { it.entry })
        assertNull(g.termsFound(g.marks("không có gì", Lang.VI), max = 6))
        // The text-list form gives the same split.
        assertEquals(terms, g.termsFound(text.split('\n'), Lang.VI, max = 1))
    }

    @Test
    fun traceNamesThePackageTheSpanAndTheEntry() {
        val text = "Khởi động lại bộ định tuyến và mở thư mục."
        val marks = g.marks(text, Lang.VI)
        val sha = "5e08fe3fefe665d7732d91197ecaffad11166a0108650f562c4370d1540af472"
        val line = GlossaryTrace.lookup(g, sha, "dich#3", Lang.VI, text, marks)
        assertEquals(
            "lookup request=dich#3 glossary=v50/r02 sha256=5e08fe3fefe6 lang=vi B=\"Khởi động lại bộ định tuyến và mở thư mục.\" " +
                "matches=[14-27 vi:\"bộ định tuyến\" -> \"router\" marked; 38-41 vi:\"mục\" -> \"category\" listed:SYLLABLE]",
            line,
        )
        // The note line repeats the request and the package hash, then everything the note shows.
        assertEquals(
            "shown request=dich#3 glossary=v50/r02 sha256=5e08fe3fefe6 span=14-27 B[span]=\"bộ định tuyến\" " +
                "entry=vi:\"bộ định tuyến\" translation=\"router\" definition_vi=\"định nghĩa\" definition_en=\"def\"",
            GlossaryTrace.shown(g, sha, "dich#3", marks[0], text),
        )
    }

    /** Core: another package fixture changes the expected lookup, never the translation B. */
    @Test
    fun anotherPackageChangesTheMarksNotTheTranslation() {
        val text = "Khởi động lại bộ định tuyến và kiểm tra GPS."
        val before = text
        val other = Glossary.of(listOf(e("định tuyến", "vi", "routing"), gps), version = 51, revision = "r03")
        assertEquals(listOf("bộ định tuyến", "GPS"), g.marks(text, Lang.VI).map { text.substring(it.start, it.end) })
        assertEquals(listOf("định tuyến", "GPS"), other.marks(text, Lang.VI).map { text.substring(it.start, it.end) })
        assertEquals(listOf("routing", "GPS"), other.marks(text, Lang.VI).map { it.entry.translation })
        assertEquals(before, text)
    }
}
