package vn.viettechtrans.app.mt

import kotlinx.coroutines.flow.StateFlow

enum class TranslatorKind {
    /** Main-Core MT package (Phase 03 Student, packaged in Phase 04). */
    CORE_MT,
}

data class TranslatorInfo(
    /** e.g. "core-mt:<package_id>"; written into history and evidence. */
    val id: String,
    val kind: TranslatorKind,
    val version: String,
    val directions: Set<Direction>,
    val offlineEvidenceEligible: Boolean,
    /** Artifact path -> sha256, copied into evidence. */
    val artifacts: Map<String, String> = emptyMap(),
)

sealed interface TranslatorStatus {
    data object NotPrepared : TranslatorStatus
    data class Preparing(val progress: Float?) : TranslatorStatus
    data object Ready : TranslatorStatus

    data class Unavailable(val reasonVi: String) : TranslatorStatus
}

/** [details]: optional engine timings/counters such as encoder_ms or decode_steps. */
data class TranslationResult(
    val text: String,
    val details: Map<String, Long> = emptyMap(),
    /** The decoded output before the app's repeat cleanup (policy R11); null when the engine does not report it. */
    val rawText: String? = null,
    /** R11 changed the output (policy flag repeat_cleanup_applied). */
    val repeatCleanupApplied: Boolean = false,
    /** Token ids of every source segment (policy §8 evidence: source_ids). */
    val sourceIds: List<IntArray> = emptyList(),
    /**
     * R10 (greedy packages, mt_package_v3.md §6): at least one segment reached the length limit before the model
     * produced EOS, so the translation may be cut short. The text is never completed or trimmed (R11 still applies).
     */
    val unfinished: Boolean = false,
    /**
     * Characters of the source the engine's tokenizer cannot read (`<unk>`), as typed, distinct: no output can contain
     * them (T5: [vn.viettechtrans.app.mt.t5.T5Tokenizer.unreadable]). R12 names them when a lost literal holds one.
     * Empty when the engine does not report it (Marian).
     */
    val unreadable: List<String> = emptyList(),
    /**
     * The part of [unreadable] that loses more than marks that only change drawing (emoji style, keycap frame of "2️⃣",
     * ZWJ): the model still reads the 2 of "2️⃣". R08 flags the ones that carry meaning
     * ([vn.viettechtrans.app.mt.rules.TextRules.unreadableSymbols]).
     */
    val unreadableContent: List<String> = unreadable,
    /**
     * Characters of the source the tokenizer reads as other characters, as typed, distinct: "…" is read as "...", "²"
     * as "2", a zero-width space as a space. No output can contain them as typed, so R12 names them too when a lost
     * literal holds one (`fetch(…)`). The meaning mostly stays, except for a superscript or subscript after a digit
     * ("2³²" read as "232"), which R08 flags ([vn.viettechtrans.app.mt.rules.TextRules.rewrittenNumbers]). Empty when
     * the engine does not report it (Marian).
     */
    val rewritten: List<String> = emptyList(),
)

sealed class MtException(message: String, cause: Throwable? = null) : Exception(message, cause) {
    class NotReady(message: String) : MtException(message)
    class InputTooLong(val tokens: Int, val max: Int) : MtException("Câu quá dài ($tokens/$max token)")
    class RuntimeFailure(cause: Throwable) : MtException("Lỗi bộ dịch", cause)
}

/**
 * Boundary between the app and any MT engine. The pipeline normalizes input with
 * [MtInputNormalizer], measures `translate()` and runs the watchdog; the translator
 * owns prefixes, tokenization and over-length handling
 * (docs/contracts/mt_package_v2.md).
 */
interface Translator : AutoCloseable {
    val info: TranslatorInfo
    val status: StateFlow<TranslatorStatus>

    /** Idempotent: load sessions (or download models in the dev flavor) for [directions]. */
    suspend fun prepare(directions: Set<Direction>)

    /** [text] is already normalized. Implementations should stay cancellable between decode steps. */
    suspend fun translate(direction: Direction, text: String): TranslationResult

    /** Free native memory for [directions] (RAM policy). */
    fun release(directions: Set<Direction>)

    /**
     * Strings the engine's tokenizer reads as control tokens wherever they occur, also inside the user's text (Hugging
     * Face default, as Core evaluated), so the model never sees them as characters and no output can contain them.
     * MtStep names them when R12 rejects an output that lost one, since retrying cannot help.
     */
    val controlTokens: Set<String> get() = emptySet()
}
