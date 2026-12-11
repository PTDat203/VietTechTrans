package vn.viettechtrans.app.mt.t5

import vn.viettechtrans.app.mt.MtPackageManifestV3

/**
 * Decoding settings of a v3 package (manifest `generation`: greedy and max_new_tokens from Core's evaluation protocol
 * `protocol.decoding`, token ids from the candidate's generation_config; tools/mt/package_mt.py `core9_generation`) and
 * the app's output cap on top of them (docs/contracts/mt_package_v3.md §6).
 */
data class GreedyParams(
    /** Core 9 protocol: 391. */
    val maxNewTokens: Int,
    val decoderStartId: Int,
    val eosId: Int,
) {
    /**
     * App policy R10 (contract §6, `app_max_new_tokens` in tools/mt/t5_ref.py): at most 2 x source ids + 20 new tokens,
     * source ids counting the direction prefix and `</s>`, and never more than [maxNewTokens]; the same formula as v2
     * (marian.GenerationParams.maxLengthFor). Greedy decoding is prefix-stable, so a capped output is the first tokens of
     * the uncapped one; an output stopped by the cap is reported unfinished, never completed or trimmed.
     */
    fun maxNewTokensFor(srcLen: Int): Int = minOf(maxNewTokens, LENGTH_CAP_RATIO * srcLen + LENGTH_CAP_SLACK)

    companion object {
        const val LENGTH_CAP_RATIO = 2
        const val LENGTH_CAP_SLACK = 20

        fun of(g: MtPackageManifestV3.Generation) = GreedyParams(g.maxNewTokens, g.decoderStartTokenId, g.eosTokenId)
    }
}

/** Output of [greedyDecode] for one source; field names as `GreedyResult` in tools/mt/t5_ref.py. */
class GreedyOutput(
    /** Generated ids without the decoder start token; ends with EOS when the model produced it. */
    val ids: IntArray,
    /** EOS was generated (Core: `eos_found`). */
    val eosFound: Boolean,
    /** [ids] reached the cap, also when EOS is the last allowed token (Core: `cap_hit`). */
    val capHit: Boolean,
    /** Decoder steps run (= ids.size). */
    val steps: Int,
) {
    /** The cap stopped decoding before EOS: shown as is, flagged R10 "may be unfinished" (contract §6). */
    val unfinished: Boolean get() = !eosFound
}

/**
 * Greedy decoding of transformers 4.57 `generate(num_beams=1, do_sample=False)` with no logits processor (Core 9's
 * protocol, port of `greedy` in tools/mt/t5_ref.py): each step takes the argmax of [step]'s scores for the previous
 * token ([startId] first), a tie going to the lower id like torch.argmax; decoding stops after EOS or [maxNewTokens]
 * tokens. Nothing is appended at the cap. [checkCancelled] runs before every step and may throw to abort.
 */
fun greedyDecode(
    startId: Int,
    eosId: Int,
    maxNewTokens: Int,
    step: (token: Int) -> FloatArray,
    checkCancelled: () -> Unit = {},
): GreedyOutput {
    val ids = IntArray(maxOf(maxNewTokens, 0))
    var n = 0
    var last = startId
    var eos = false
    while (n < maxNewTokens) {
        checkCancelled()
        last = argmax(step(last))
        ids[n++] = last
        if (last == eosId) {
            eos = true
            break
        }
    }
    return GreedyOutput(ids.copyOf(n), eos, capHit = n >= maxNewTokens, steps = n)
}

/** Index of the largest score, the first one on ties; a NaN counts as the largest, like torch.argmax and numpy.argmax. */
internal fun argmax(scores: FloatArray): Int {
    require(scores.isNotEmpty()) { "empty scores" }
    var best = 0
    var bestScore = scores[0]
    if (bestScore.isNaN()) return 0
    for (i in 1 until scores.size) {
        val s = scores[i]
        if (s > bestScore) {
            best = i
            bestScore = s
        } else if (s.isNaN()) {
            return i
        }
    }
    return best
}
