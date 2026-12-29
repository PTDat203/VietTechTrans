package vn.viettechtrans.app.ui.conversation

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test
import vn.viettechtrans.app.mt.glossary.Glossary
import vn.viettechtrans.app.mt.glossary.GlossaryEntry
import vn.viettechtrans.app.mt.glossary.TermLookup
import vn.viettechtrans.app.mt.rules.RuleNote
import vn.viettechtrans.app.turn.MessageStatus
import vn.viettechtrans.app.turn.Party

/**
 * DR-12 in Hội thoại: only the model's translations are marked, in the listener's language (Party A speaks Vietnamese,
 * so its bubble's translation is English), and a translation is looked up once.
 */
class ConversationTermMarksTest {
    private val g = Glossary.of(
        listOf(
            GlossaryEntry("en", "router", "bộ định tuyến", "Device that forwards packets", "Thiết bị chuyển gói tin"),
            GlossaryEntry("vi", "bộ định tuyến", "router", "Device that forwards packets", "Thiết bị chuyển gói tin"),
        ),
    )

    private val lookup = TermLookup(g)

    private fun msg(turn: Int, party: Party, translation: String?, status: MessageStatus = MessageStatus.OK, notes: List<RuleNote> = emptyList()) =
        ChatMessage(turn = turn, party = party, source = "src", translation = translation, status = status, createdAtMs = 1L, notes = notes)

    @Test
    fun onlyModelTranslationsAreMarked() {
        assertTrue(msg(1, Party.A, "Restart the router.").isModelTranslation())
        assertTrue(msg(1, Party.A, "Restart the router.", MessageStatus.NOT_PLAYED).isModelTranslation())
        assertFalse(msg(1, Party.A, null, MessageStatus.TRANSLATING).isModelTranslation())
        assertFalse(msg(1, Party.A, null, MessageStatus.INVALID).isModelTranslation())
        assertFalse(msg(1, Party.A, null, MessageStatus.FAILED).isModelTranslation())
        // R03/R04: the typed text was kept without the model.
        assertFalse(msg(1, Party.A, "router", notes = listOf(RuleNote.KEPT_LITERAL)).isModelTranslation())
        assertFalse(msg(1, Party.A, "router", notes = listOf(RuleNote.CONTEXT_TERM)).isModelTranslation())
        assertTrue(msg(1, Party.A, "router", notes = listOf(RuleNote.SHORT_INPUT)).isModelTranslation())
    }

    @Test
    fun eachBubbleIsLookedUpInTheListenersLanguage() {
        val messages = listOf(
            msg(1, Party.A, "Please restart the router."),
            msg(2, Party.B, "Vui lòng khởi động lại bộ định tuyến."),
            msg(3, Party.A, "router", notes = listOf(RuleNote.KEPT_LITERAL)),
        )
        val marks = termMarksOf(messages, lookup)
        assertEquals(setOf(1, 2), marks.keys)
        assertEquals(listOf("en" to "router"), marks.getValue(1).second.map { it.entry.language to it.entry.term })
        assertEquals(listOf("vi" to "bộ định tuyến"), marks.getValue(2).second.map { it.entry.language to it.entry.term })
        val notes = ConversationTermNotes(g, marks, sha256 = "abc")
        assertEquals(marks.getValue(2).second, notes.notesFor(messages[1]).marks)
        assertEquals("turn#2", notes.notesFor(messages[1]).request)
        assertEquals("abc", notes.notesFor(messages[1]).sha256)
        assertEquals(emptyList<Any>(), notes.notesFor(messages[2]).marks)
    }

    /**
     * Marks are kept by turn: until they are computed again, a bubble whose translation differs from the one they were
     * computed for (re-translated, or another conversation reusing the turn number) gets none, never someone else's.
     */
    @Test
    fun marksOfAnotherTranslationAreNeverShown() {
        val marks = termMarksOf(listOf(msg(1, Party.A, "Please restart the router.")), lookup)
        val notes = ConversationTermNotes(g, marks)
        assertEquals(1, notes.notesFor(msg(1, Party.A, "Please restart the router.")).marks.size)
        assertEquals(emptyList<Any>(), notes.notesFor(msg(1, Party.A, "The router is fine now, thanks.")).marks)
        assertEquals(emptyList<Any>(), notes.notesFor(msg(1, Party.A, "Please restart the router.", notes = listOf(RuleNote.KEPT_LITERAL))).marks)
        // No glossary (switch off, or not loaded yet): nothing.
        assertEquals(null, ConversationTermNotes(marks = marks).notesFor(msg(1, Party.A, "Please restart the router.")).glossary)
    }

    @Test
    fun anUnchangedTranslationIsNotLookedUpAgain() {
        val first = termMarksOf(listOf(msg(1, Party.A, "Restart the router.")), lookup)
        val same = termMarksOf(listOf(msg(1, Party.A, "Restart the router.", MessageStatus.NOT_PLAYED)), lookup, first)
        assertSame(first.getValue(1), same.getValue(1))
        // ✎ then "Dịch lại": a new translation of the same turn is looked up again.
        val edited = termMarksOf(listOf(msg(1, Party.A, "Restart the modem.")), lookup, first)
        assertEquals(emptyList<Any>(), edited.getValue(1).second)
    }

    /** DR-13: what was said is marked in the speaker's language, whatever became of its translation. */
    @Test
    fun sourceSentencesAreMarkedInTheSpeakersLanguage() {
        val a = msg(1, Party.A, null, MessageStatus.TRANSLATING).copy(source = "Khởi động lại bộ định tuyến")
        val b = msg(2, Party.B, null, MessageStatus.FAILED).copy(source = "The router is down")
        val kept = msg(3, Party.B, "router", notes = listOf(RuleNote.KEPT_LITERAL)).copy(source = "router")
        val marks = sourceMarksOf(listOf(a, b, kept), lookup)
        val notes = ConversationTermNotes(g, sourceMarks = marks)
        assertEquals(listOf("vi"), notes.sourceNotesFor(a).marks.map { it.entry.language })
        assertEquals("turn#1/nguon", notes.sourceNotesFor(a).request)
        assertEquals(listOf("en"), notes.sourceNotesFor(b).marks.map { it.entry.language })
        assertEquals(1, notes.sourceNotesFor(kept).marks.size)
        // Reused while unchanged; never shown for a corrected sentence or for the other speaker's same words.
        assertSame(marks.getValue(1 to Party.A), sourceMarksOf(listOf(a), lookup, marks).getValue(1 to Party.A))
        assertEquals(emptyList<Any>(), notes.sourceNotesFor(a.copy(source = "Khởi động lại modem")).marks)
        assertEquals(emptyList<Any>(), sourceMarksOf(listOf(kept.copy(party = Party.A)), lookup, marks).getValue(3 to Party.A).second)
    }
}
