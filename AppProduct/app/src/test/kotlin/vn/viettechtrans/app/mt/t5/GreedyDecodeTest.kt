package vn.viettechtrans.app.mt.t5

import kotlinx.coroutines.CancellationException
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * [greedyDecode] without ONNX Runtime (docs/contracts/mt_package_v3.md §6, `greedy` in tools/mt/t5_ref.py): argmax per
 * step with ties to the lower id, stop at EOS or the cap, flags as Core reports them, cancellation between steps.
 */
class GreedyDecodeTest {
    private val start = 0
    private val eos = 1
    private val vocab = 8

    /** A fake decoder that answers [script] in order (one-hot scores), recording the tokens it was fed. */
    private class Scripted(private val vocab: Int, private val script: List<Int>) {
        val fed = ArrayList<Int>()

        fun step(token: Int): FloatArray {
            val next = script[fed.size]
            fed += token
            return FloatArray(vocab) { if (it == next) 0f else -5f }
        }
    }

    @Test
    fun stopsAtEosAndFeedsBackThePreviousToken() {
        val model = Scripted(vocab, listOf(5, 7, eos, 3))
        val out = greedyDecode(start, eos, maxNewTokens = 10, step = model::step)
        assertArrayEquals(intArrayOf(5, 7, eos), out.ids)
        assertEquals(listOf(start, 5, 7), model.fed)
        assertTrue(out.eosFound)
        assertFalse(out.capHit)
        assertFalse(out.unfinished)
        assertEquals(3, out.steps)
    }

    @Test
    fun capWithoutEosIsUnfinished() {
        val model = Scripted(vocab, List(20) { 4 })
        val out = greedyDecode(start, eos, maxNewTokens = 6, step = model::step)
        assertArrayEquals(IntArray(6) { 4 }, out.ids)
        assertFalse(out.eosFound)
        assertTrue(out.capHit)
        assertTrue(out.unfinished)
        assertEquals(6, out.steps)
        // Nothing is appended at the cap: the model was asked exactly 6 times.
        assertEquals(6, model.fed.size)
    }

    /** Core counts a cap hit when EOS is the last allowed token; the output is still finished. */
    @Test
    fun eosOnTheLastAllowedTokenIsCapHitButFinished() {
        val out = greedyDecode(start, eos, maxNewTokens = 3, step = Scripted(vocab, listOf(6, 6, eos))::step)
        assertArrayEquals(intArrayOf(6, 6, eos), out.ids)
        assertTrue(out.eosFound)
        assertTrue(out.capHit)
        assertFalse(out.unfinished)
    }

    @Test
    fun tiesGoToTheLowerIdLikeTorchArgmax() {
        var calls = 0
        val out = greedyDecode(start, eos, maxNewTokens = 2, step = {
            calls++
            // ids 3 and 6 tie for the maximum; then EOS ties with 7 and wins as the lower id.
            if (calls == 1) floatArrayOf(-9f, -9f, -9f, -0.5f, -9f, -9f, -0.5f, -9f) else floatArrayOf(-9f, -0.1f, -9f, -9f, -9f, -9f, -9f, -0.1f)
        })
        assertArrayEquals(intArrayOf(3, eos), out.ids)
        assertTrue(out.eosFound)
    }

    @Test
    fun argmaxEdgeCases() {
        assertEquals(0, argmax(FloatArray(5) { Float.NEGATIVE_INFINITY }))
        assertEquals(2, argmax(floatArrayOf(-1f, -2f, Float.NaN, 0f, Float.NaN)))
        assertEquals(0, argmax(floatArrayOf(Float.NaN, 5f)))
        assertEquals(1, argmax(floatArrayOf(-3f, -1f, -2f)))
        assertThrows(IllegalArgumentException::class.java) { argmax(FloatArray(0)) }
    }

    @Test
    fun cancellationIsCheckedBeforeEveryStep() {
        val model = Scripted(vocab, List(50) { 4 })
        var checks = 0
        assertThrows(CancellationException::class.java) {
            greedyDecode(start, eos, maxNewTokens = 50, step = model::step, checkCancelled = {
                if (++checks == 4) throw CancellationException("MT cancelled")
            })
        }
        // Three steps ran; the fourth was never started.
        assertEquals(3, model.fed.size)
    }

    @Test
    fun zeroCapRunsNoStep() {
        val out = greedyDecode(start, eos, maxNewTokens = 0, step = { error("no step expected") })
        assertEquals(0, out.ids.size)
        assertTrue(out.capHit)
        assertTrue(out.unfinished)
    }

    /** min(max_new_tokens, 2 x source ids + 20), as app_max_new_tokens in tools/mt/t5_ref.py. */
    @Test
    fun appCapFollowsTheSourceLength() {
        val p = GreedyParams(maxNewTokens = 391, decoderStartId = 0, eosId = 1)
        assertEquals(2 * 5 + 20, p.maxNewTokensFor(5))
        assertEquals(2 * 185 + 20, p.maxNewTokensFor(185))
        assertEquals(391, p.maxNewTokensFor(186))
        assertEquals(391, p.maxNewTokensFor(500))
        assertEquals(GreedyParams.LENGTH_CAP_RATIO * 10 + GreedyParams.LENGTH_CAP_SLACK, p.maxNewTokensFor(10))
    }
}
