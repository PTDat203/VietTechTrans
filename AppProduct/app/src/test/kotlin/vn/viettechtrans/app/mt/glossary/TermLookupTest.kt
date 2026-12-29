package vn.viettechtrans.app.mt.glossary

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test
import vn.viettechtrans.app.mt.Lang

/** DR-13: loanwords and the app's own notes on top of Core's glossary, with the packaged notes file. */
class TermLookupTest {
    private fun e(language: String, term: String, translation: String) = GlossaryEntry(language, term, translation, "def", "định nghĩa")

    private val core = Glossary.of(
        listOf(
            e("en", "token", "token"), e("en", "metadata", "metadata"), e("en", "router", "bộ định tuyến"), e("en", "network", "mạng"),
            e("en", "database server cluster", "cụm máy chủ dữ liệu"), e("vi", "bộ định tuyến", "router"), e("vi", "mục", "category"), e("vi", "mã", "locker code"),
        ),
        version = 50, revision = "r02",
    )
    private val notes = AppTerms.parse(File("src/main/assets/${AppTerms.ASSET}").readText())
    private val lookup = TermLookup(core, notes)

    private fun marked(text: String, language: Lang, l: TermLookup = lookup) =
        l.marks(text, language).filter { it.marked }.map { text.substring(it.start, it.end) }

    @Test
    fun tokenIsMarkedAndExplainedInBothLanguages() {
        for ((text, language) in listOf("The token has expired." to Lang.EN, "Token đã hết hạn." to Lang.VI)) {
            val m = lookup.marks(text, language).single()
            assertEquals("token", text.substring(m.start, m.end).lowercase())
            assertTrue("Core's own entry is kept", !m.entry.fromApp)
            assertTrue(m.detail, "bảo mật" in m.detail && "AI" in m.detail)
        }
        assertEquals(listOf("tokens"), marked("The model reads 100 tokens.", Lang.EN))
        // Core alone already says Vietnamese keeps the word, also without the app's file.
        assertEquals(listOf("metadata"), marked("Xem metadata của router", Lang.VI, TermLookup(core)))
    }

    @Test
    fun commonTermsCoreLacksComeFromTheApp() {
        val text = "Máy chủ mất kết nối tới cơ sở dữ liệu.\nKhởi động lại server"
        val marks = lookup.marks(text, Lang.VI)
        assertEquals(listOf("Máy chủ" to "server", "cơ sở dữ liệu" to "database", "server" to "máy chủ"), marks.map { text.substring(it.start, it.end) to it.entry.translation })
        assertTrue(marks.all { it.entry.fromApp && it.detail.isNotEmpty() })
        assertEquals(listOf("servers", "database"), marked("Both servers share one database.", Lang.EN))
        // One row of the card for all forms of a note.
        assertEquals(listOf("máy chủ", "cơ sở dữ liệu"), core.termsFound(marks, max = 6)!!.entries.map { it.term })
    }

    @Test
    fun theLongestTermWinsAndCoresMatchesStayInTheResult() {
        val text = "A neural network on the network"
        val marks = lookup.marks(text, Lang.EN)
        assertEquals(listOf("neural network", "network"), marked(text, Lang.EN))
        assertEquals(core.marks(text, Lang.EN).map { it.start to it.entry }, marks.filter { !it.entry.fromApp }.map { it.start to it.entry })
        assertEquals(1, marks.count { it.covered })
        // A longer Core match is never replaced.
        assertEquals(listOf("database server cluster"), marked("the database server cluster", Lang.EN))
        // "mục" and "mã" are syllables of the app's terms: no longer listed as doubtful.
        val vi = lookup.marks("Mở thư mục chứa mã nguồn", Lang.VI)
        assertEquals(listOf("thư mục", "mã nguồn"), core.termsFound(vi, max = 6)!!.entries.map { it.term })
        assertEquals(emptyList<DoubtfulTerm>(), core.termsFound(vi, max = 6)!!.doubtful)
        val trace = GlossaryTrace.lookup(core, "abc", "dich#1/nguon", Lang.EN, text, marks)
        assertTrue(trace, "\"network\" -> \"mạng\" covered" in trace && "\"mạng nơ-ron\" marked app-note" in trace)
    }

    @Test
    fun vietnameseWordsAreNotMistakenForAcronyms() {
        assertEquals(emptyList<String>(), marked("Ai trồng hoa lan ở đây?", Lang.VI))
        // Seen on Validation: the syllables of "khoa học máy tính" hold "học máy".
        assertEquals(emptyList<String>(), marked("Sinh viên khoa học máy tính", Lang.VI))
        assertEquals(listOf("học máy"), marked("Mô hình học máy trong khoa học máy tính", Lang.VI))
        assertEquals(listOf("AI", "LAN"), marked("Dùng AI để theo dõi LAN", Lang.VI))
    }

    @Test
    fun withoutNotesAndLoanwordsTheResultIsCoresOwn() {
        val plain = Glossary.of(listOf(e("vi", "bộ định tuyến", "router")))
        val text = "Bộ định tuyến và server"
        assertEquals(plain.marks(text, Lang.VI), TermLookup(plain).marks(text, Lang.VI))
    }

    @Test
    fun invalidNotesAreRejected() {
        fun file(entry: String, schema: Int = 1) = """{"schema_version":$schema,"kind":"app-term-notes","version":1,"entries":[$entry]}"""
        fun entry(id: String, en: String, detail: String = "d") =
            """{"id":"$id","en":["$en"],"vi":["$id"],"definition_en":"a","definition_vi":"b","detail_vi":"$detail"}"""
        assertNotNull(AppTerms.parse(file(entry("a", "x"))))
        for (bad in listOf("{", file(entry("a", "x"), schema = 2), file(entry("a", "x") + "," + entry("a", "y")), file(entry("a", "x") + "," + entry("b", "X")), file(entry("a", "x", detail = " ")))) {
            assertThrows(bad, IllegalArgumentException::class.java) { AppTerms.parse(bad) }
        }
    }
}
