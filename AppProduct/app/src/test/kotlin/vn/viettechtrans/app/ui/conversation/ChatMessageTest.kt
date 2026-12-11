package vn.viettechtrans.app.ui.conversation

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import vn.viettechtrans.app.turn.ConvEffect
import vn.viettechtrans.app.turn.MessageStatus
import vn.viettechtrans.app.turn.Party

/** The R12 reason on a bubble: set by an INVALID result, gone after the next try, saved with the conversation. */
class ChatMessageTest {
    private val reason = "Bản dịch làm mất `npm test`."
    private val asked = ChatMessage(turn = 1, party = Party.A, source = "Chạy `npm test` trước", createdAtMs = 1L, typed = true)
    private val invalid = asked.withTranslation(ConvEffect.SetTranslation(1, null, MessageStatus.INVALID, 40, message = reason))

    @Test
    fun anInvalidResultKeepsItsReasonUntilTheNextTry() {
        assertEquals(MessageStatus.INVALID, invalid.status)
        assertEquals(reason, invalid.invalidMessage)
        assertEquals(40L, invalid.timings.mtMs)
        // A later result for the same turn has no reason any more.
        val ok = invalid.withTranslation(ConvEffect.SetTranslation(1, "Run `npm test` first", MessageStatus.OK, 30))
        assertEquals(MessageStatus.OK, ok.status)
        assertNull(ok.invalidMessage)
        // Correcting the source (✎) translates it again from scratch.
        val edited = invalid.withSource(ConvEffect.ReplaceSource(1, "Chạy `npm run test` trước", Party.A))
        assertEquals(MessageStatus.TRANSLATING, edited.status)
        assertNull(edited.translation)
        assertNull(edited.invalidMessage)
        assertTrue(edited.edited)
    }

    @Test
    fun theReasonIsSavedAndShownAgainFromHistory() {
        assertEquals(reason, invalid.toStored().invalidMessage)
        assertEquals(invalid, invalid.toStored().toChat())
        val ok = asked.copy(translation = "Run `npm test` first", status = MessageStatus.OK)
        assertNull(ok.toStored().invalidMessage)
        assertEquals(ok, ok.toStored().toChat())
    }
}
