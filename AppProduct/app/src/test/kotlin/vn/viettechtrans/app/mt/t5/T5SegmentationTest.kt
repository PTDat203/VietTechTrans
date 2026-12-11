package vn.viettechtrans.app.mt.t5

import java.io.File
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test
import vn.viettechtrans.app.mt.Segmenter
import vn.viettechtrans.app.mt.rules.RuleLexicon
import vn.viettechtrans.app.mt.rules.TextRules

/**
 * Policy R09 ([Segmenter], moved out of MarianEngine and shared with [T5Engine]): first on a character budget, then
 * with the T5 tokenizer and the app's literal ranges (TextRules.literals, as AppContainer passes them), where a URL or
 * a code span must never be split. The tokenizer tests use the installed v3 package, else the exported parity
 * fixtures (same files), and are skipped without either.
 */
class T5SegmentationTest {
    private val rules by lazy { TextRules(RuleLexicon.parse(File("src/main/assets/${RuleLexicon.ASSET}").readText())) }
    private val literalRanges: (String) -> List<IntRange> = { t -> rules.literals.spans(t).map { it.start until it.end } }

    private fun byLength(max: Int, protect: (String) -> List<IntRange> = { emptyList() }) = Segmenter({ it.length <= max }, protect)

    @Test
    fun textThatFitsIsReturnedAsIs() {
        assertEquals(listOf("  Hello. World  "), byLength(100).segment("  Hello. World  "))
    }

    @Test
    fun sentencesArePackedUpToTheLimit() {
        assertEquals(
            listOf("One two. Three four.", "Five six!", "Seven eight? Nine."),
            byLength(20).segment("One two. Three four. Five six! Seven eight? Nine."),
        )
    }

    @Test
    fun protectedRangesAreNeverCut() {
        // A sentence break inside a protected range is not a cut.
        val text = "Xem a.b.c ngay. Sau đó đọc tiếp phần còn lại."
        val start = text.indexOf("ngay. Sau")
        assertEquals(listOf("Xem a.b.c ngay.", "Sau đó đọc tiếp phần", "còn lại."), byLength(20).segment(text))
        assertEquals(listOf("Xem a.b.c ngay. Sau", "đó đọc tiếp phần còn", "lại."), byLength(20) { listOf(start until start + 9) }.segment(text))
        // Neither is a space inside a protected range.
        assertEquals(listOf("aaaa bbbb", "cccc dddd", "eeee"), byLength(10).segment("aaaa bbbb cccc dddd eeee"))
        assertEquals(listOf("aaaa", "bbbb cccc", "dddd eeee"), byLength(10) { listOf(5 until 14) }.segment("aaaa bbbb cccc dddd eeee"))
    }

    @Test
    fun runWithoutBreaksIsCutBetweenCharactersKeepingSurrogatePairs() {
        val run = "😀".repeat(12)
        val parts = byLength(5).segment(run)
        assertEquals(run, parts.joinToString(""))
        assertTrue(parts.all { it.length <= 5 && !Character.isLowSurrogate(it[0]) && !Character.isHighSurrogate(it.last()) })
    }

    private fun tokenizer(): T5Tokenizer {
        val tok = T5PackageFixtures.tokenizer
        assumeTrue("No v3 package and no .cache/mt/fixtures/t5_tokenizer: run python -I tools/mt/t5_tokenizer_fixtures.py", tok != null)
        return tok!!
    }

    private fun segmenter(tok: T5Tokenizer, prefix: String, protect: (String) -> List<IntRange> = literalRanges) =
        T5Engine.segmenter(tok, prefix, TextRules.MAX_SOURCE_IDS, protect)

    private fun assertFitAndLossless(tok: T5Tokenizer, prefix: String, text: String, segments: List<String>) {
        assertTrue("${segments.size} segments", segments.size > 1)
        assertTrue(segments.all { tok.encode(prefix + it).size <= TextRules.MAX_SOURCE_IDS })
        assertEquals(text.split(Regex("\\s+")).filter { it.isNotEmpty() }, segments.flatMap { it.split(" ") })
    }

    /** Long texts with [literal] at every sentence position: whichever segment gets it gets all of it. */
    private fun assertNeverSplit(literal: String, protect: (String) -> List<IntRange> = literalRanges): Int {
        val tok = tokenizer()
        var split = 0
        for ((prefix, sentence) in listOf(
            "vi: " to "Đây là một câu tiếng Việt khá dài để tách đoạn.",
            "en: " to "This is a fairly long English sentence used to split the input.",
        )) {
            val sentences = List(60) { sentence }
            for (at in 0..sentences.size) {
                val text = (sentences.take(at) + "Xem $literal để biết thêm." + sentences.drop(at)).joinToString(" ")
                assertTrue(tok.encode(prefix + text).size > TextRules.MAX_SOURCE_IDS)
                val segments = segmenter(tok, prefix, protect).segment(text)
                assertFitAndLossless(tok, prefix, text, segments)
                if (segments.none { literal in it }) split++
            }
        }
        return split
    }

    @Test
    fun urlIsNeverSplit() {
        assertEquals(0, assertNeverSplit("https://example.com/docs/api/v1/users?id=42&sort=name"))
    }

    /** A code span holds ". " and ": ", which are sentence breaks outside it. */
    @Test
    fun codeSpanWithSentenceBreaksIsNeverSplit() {
        val code = "`git commit -m \"fix: update docs. See notes\"`"
        assertEquals(0, assertNeverSplit(code))
        // Without the literal ranges the same texts do get cut inside the span: the protection is what keeps it.
        assertTrue(assertNeverSplit(code) { emptyList() } > 0)
    }

    /** "a." repeated has no break the policy accepts: the run is cut between characters, nothing is lost. */
    @Test
    fun runWithoutAllowedBreaksIsCutBetweenCharacters() {
        val tok = tokenizer()
        for (prefix in listOf("vi: ", "en: ")) {
            var dots = "a.".repeat(250)
            while (tok.encode(prefix + dots).size <= TextRules.MAX_SOURCE_IDS) dots += "a.".repeat(50)
            val parts = segmenter(tok, prefix).segment(dots)
            assertTrue(parts.size > 1)
            assertTrue(parts.all { tok.encode(prefix + it).size <= TextRules.MAX_SOURCE_IDS })
            assertEquals(dots, parts.joinToString(""))
        }
    }
}
