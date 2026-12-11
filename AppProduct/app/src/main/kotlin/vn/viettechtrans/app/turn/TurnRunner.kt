package vn.viettechtrans.app.turn

import java.util.Locale
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonObjectBuilder
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import vn.viettechtrans.app.AppContainer
import vn.viettechtrans.app.mt.CoreMt
import vn.viettechtrans.app.mt.Direction
import vn.viettechtrans.app.mt.Lang
import vn.viettechtrans.app.mt.MtException
import vn.viettechtrans.app.mt.MtInputNormalizer
import vn.viettechtrans.app.mt.TranslationResult
import vn.viettechtrans.app.mt.Translator
import vn.viettechtrans.app.mt.rules.OutputCheck
import vn.viettechtrans.app.mt.rules.RuleLog
import vn.viettechtrans.app.mt.rules.RuleNote
import vn.viettechtrans.app.mt.rules.TextRules
import vn.viettechtrans.app.speech.ListenConfig
import vn.viettechtrans.app.speech.ListenOutcome
import vn.viettechtrans.app.speech.Listener
import vn.viettechtrans.app.speech.Speaker
import vn.viettechtrans.app.speech.nowMs
import vn.viettechtrans.app.text.SttPostProcessor

/** Result of the translation step of one turn. */
sealed interface MtOutcome {
    /**
     * [notes]: output rules that fired (R08 lost terms or unreadable symbols, R10 output stopped by the length limit, R11
     * repeats collapsed); [checkTerms]: the terms R08 lost.
     */
    data class Ok(
        val text: String,
        val mtMs: Long,
        val notes: List<RuleNote> = emptyList(),
        val checkTerms: List<String> = emptyList(),
    ) : MtOutcome

    data object NoTranslator : MtOutcome
    data class Failed(val message: String) : MtOutcome

    /** R12: the model answered but the output is structurally invalid (empty, or lost a URL/e-mail/code/HTTP status). */
    data class Invalid(val message: String, val mtMs: Long) : MtOutcome
}

/**
 * The steps of one turn shared by the Dịch and Hội thoại screens:
 * listen (mic → VAD → STT), clean the transcript, translate, speak.
 */
class TurnRunner(private val c: AppContainer) {
    companion object {
        const val MT_WATCHDOG_MS = 10_000L

        /** Policy R12 message. */
        const val INVALID_OUTPUT = "Không thể tạo bản dịch hợp lệ. Hãy thử lại hoặc nhập câu rõ hơn."

        /** Policy R12 message when the lost literal is a control token of the model ([Translator.controlTokens]). */
        fun controlTokenMessage(tokens: List<String>): String =
            "Không thể tạo bản dịch hợp lệ: câu có ký hiệu điều khiển của mô hình dịch (${tokens.take(3).joinToString(", ")}). " +
                "Mô hình không đọc ký hiệu này như chữ nên không giữ được trong bản dịch. Hãy bỏ hoặc viết khác ký hiệu đó rồi dịch lại."

        /**
         * Policy R12 message when the lost literal holds characters the model cannot keep as typed ([unwritableInLost]).
         * A name with right-to-left letters is isolated (U+2068 … U+2069), so the list keeps its order in the sentence.
         */
        fun unreadableLiteralMessage(chars: List<String>): String =
            "Không thể tạo bản dịch hợp lệ: mô hình dịch không đọc hoặc không viết lại được ký hiệu " +
                "${chars.take(3).joinToString(", ") { isolated(shown(it)) }} trong địa chỉ web, email, code hoặc đường dẫn " +
                "nên không giữ nguyên được phần đó. Hãy bỏ hoặc viết khác ký hiệu đó rồi dịch lại."

        /**
         * The characters R12 names for [check]: those of the source the model reads as `<unk>` or as other characters
         * ([TranslationResult.unreadable], [TranslationResult.rewritten]) that a lost literal holds. No retry can bring
         * such a literal back. Used by the turn and by the rule case runner alike.
         */
        fun unwritableInLost(r: TranslationResult, check: OutputCheck.Invalid): List<String> =
            (r.unreadable + r.rewritten).distinct().filter { ch -> check.missing.any { it.text.contains(ch) } }

        /**
         * [cluster] as the R12 message shows it. A character that draws nothing (ZWJ, soft hyphen, variation selector,
         * tag, direction mark, Hangul filler, blank braille cell) is written as U+XXXX after the rest (the first
         * [HIDDEN_SHOWN] of them, then "…"), so a cluster that looks like a plain letter or ASCII sign ("ệ️", "=‍"), or
         * like nothing, can still be found; an emoji or other non-ASCII symbol drawn with such marks ("❤️", "👨‍💻", "2️⃣",
         * "‼️") is shown as it is.
         */
        internal fun shown(cluster: String): String {
            val cps = cluster.codePoints().toArray()
            val hidden = cps.filter(::drawsNothing)
            if (hidden.isEmpty() || cps.any { it >= 0x80 && !drawsNothing(it) && drawnSymbol(it) } || emojiStyled(cps)) return cluster
            val visible = buildString { cps.filterNot(::drawsNothing).forEach { appendCodePoint(it) } }
            val codes = hidden.take(HIDDEN_SHOWN).joinToString(" ") { String.format(Locale.ROOT, "U+%04X", it) } +
                if (hidden.size > HIDDEN_SHOWN) " …" else ""
            return if (visible.isEmpty()) codes else "$visible ($codes)"
        }

        /** At most this many hidden characters of one cluster are spelled out ([shown]): a tag run can be any length. */
        private const val HIDDEN_SHOWN = 4

        private fun drawsNothing(cp: Int): Boolean = when (Character.getType(cp).toByte()) {
            Character.FORMAT, Character.CONTROL, Character.SPACE_SEPARATOR, Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR -> true
            else -> cp in 0xFE00..0xFE0F || cp in 0xE0100..0xE01EF || cp == 0x034F || cp in BLANKS
        }

        /** Blank letters and signs: Hangul fillers, the blank braille cell, Khmer inherent vowels, Mongolian selectors. */
        private val BLANKS = setOf(0x115F, 0x1160, 0x3164, 0xFFA0, 0x2800, 0x17B4, 0x17B5, 0x180B, 0x180C, 0x180D, 0x180E, 0x180F)

        /** A pictograph, symbol or frame that is drawn as a sign of its own. */
        private fun drawnSymbol(cp: Int): Boolean = cp >= 0x1F000 || when (Character.getType(cp).toByte()) {
            Character.OTHER_SYMBOL, Character.MATH_SYMBOL, Character.CURRENCY_SYMBOL, Character.MODIFIER_SYMBOL, Character.ENCLOSING_MARK -> true
            else -> false
        }

        /**
         * One of the signs other than symbols and ASCII that the style mark U+FE0F draws as an emoji ("‼️", "⁉️", "ℹ️",
         * "〰️", "〽️": the Unicode emoji variation sequences); a letter with it ("ệ️") still looks like a letter.
         */
        private fun emojiStyled(cps: IntArray): Boolean = (1 until cps.size).any { i -> cps[i] == 0xFE0F && cps[i - 1] in EMOJI_SIGNS }

        private val EMOJI_SIGNS = setOf(0x203C, 0x2049, 0x2139, 0x3030, 0x303D)

        /** [name] between U+2068 and U+2069 when it holds a right-to-left letter (Hebrew, Arabic) or an Arabic-Indic digit. */
        private fun isolated(name: String): String {
            val rtl = name.codePoints().anyMatch {
                val d = Character.getDirectionality(it)
                d == Character.DIRECTIONALITY_RIGHT_TO_LEFT || d == Character.DIRECTIONALITY_RIGHT_TO_LEFT_ARABIC ||
                    d == Character.DIRECTIONALITY_ARABIC_NUMBER
            }
            return if (rtl) "\u2068$name\u2069" else name
        }
    }

    /** Translation and output rules on the app's translator, lexicon and rule log. */
    private val mt = MtStep(
        translator = { c.translators.active() },
        rules = { c.textRules },
        ruleLog = c.ruleLog,
        facts = { direction -> facts(direction) },
    )

    val mic get() = c.mic

    suspend fun hasTranslator(): Boolean = c.translators.active() != null

    suspend fun listen(
        lang: Lang,
        stop: Listener.StopHandle,
        onPartial: (String) -> Unit,
        onLevel: (Float) -> Unit,
        cfg: ListenConfig = ListenConfig(),
    ): ListenOutcome = c.listener.listen(lang, cfg, stop, onPartial, onLevel)

    fun clean(heard: ListenOutcome.Heard, lang: Lang): SttPostProcessor.Result =
        SttPostProcessor.process(heard.raw, lang, heard.outputStyle)

    /**
     * Normalizes the input (R01), runs the active translator, then the output rules of the text-rule policy:
     * R12 rejects a structurally invalid output, R08 flags lost lexicon terms, R10 flags an output the length limit
     * stopped before EOS (greedy packages); the output itself is never changed. Each is logged to
     * [AppContainer.ruleLog]. Calls [onSlow] after 10 s.
     *
     * A text of several lines (Dịch ảnh gives one line per block of the picture: a heading, a button, a paragraph)
     * is translated line by line and the translations keep the same lines, like the R09 segments: R01 would
     * otherwise join a heading without a full stop to the next sentence ("Cập nhật phần mềm Phiên bản mới…").
     */
    suspend fun translate(text: String, direction: Direction, onSlow: () -> Unit = {}): MtOutcome =
        mt.translate(text, direction, onSlow)

    /** R06 "Vẫn dịch": the flag language_mismatch_overridden (policy: "ghi cờ … vào log test"). */
    suspend fun logOverride(text: String, direction: Direction, guess: String) = mt.logOverride(text, direction, guess)

    /** Package and app facts of every log entry (policy §8: package ID, manifest/model hash). */
    private suspend fun facts(direction: Direction): Map<String, JsonElement> {
        val core = c.coreMt() as? CoreMt.Available
        val spec = core?.manifest?.directions?.get(direction.id)
        return buildJsonObject {
            put("package_id", core?.manifest?.packageId)
            put("package_version", core?.manifest?.packageVersion)
            put("manifest_sha256", core?.manifestSha256)
            put("model_sha256", spec?.let { s -> core.manifest.files.firstOrNull { it.path == s.model }?.sha256 })
            put("lexicon_version", c.textRules.lexicon.version)
            put("app_version", c.buildInfo.versionName)
            put("git_sha", c.buildInfo.gitSha)
        }
    }

    suspend fun speak(text: String, lang: Lang): Speaker.Result = c.speaker.speak(text, lang)

    fun stopSpeaking() = c.speaker.stop()

    /** The microphone is shared: wait until the previous capture thread has released it. */
    suspend fun awaitMicFree(timeoutMs: Long = 2_000) {
        val deadline = nowMs() + timeoutMs
        while (c.mic.isRunning && nowMs() < deadline) delay(10)
    }
}

/**
 * The translation step of [TurnRunner] without its Android parts, so JVM tests can run it with a fake [Translator]:
 * R01 per line, the model, the output checks R12/R08 and the notes R08/R10/R11, each logged to [ruleLog] after the
 * event, direction, input and the package [facts]. No rule changes the output here.
 */
internal class MtStep(
    private val translator: suspend () -> Translator?,
    private val rules: () -> TextRules,
    private val ruleLog: RuleLog,
    /** Package and app facts of every log entry (policy §8), written after event, direction and input. */
    private val facts: suspend (Direction) -> Map<String, JsonElement>,
    private val clock: () -> Long = ::nowMs,
    private val warn: (String) -> Unit = { android.util.Log.w("TurnRunner", it) },
) {
    suspend fun translate(text: String, direction: Direction, onSlow: () -> Unit = {}): MtOutcome = coroutineScope {
        val active = translator() ?: return@coroutineScope MtOutcome.NoTranslator
        val watchdog = launch {
            delay(TurnRunner.MT_WATCHDOG_MS)
            onSlow()
        }
        val t0 = clock()
        val lines = text.split('\n').map(MtInputNormalizer::normalize).filter { it.isNotEmpty() }
        val source = lines.joinToString("\n")
        try {
            active.prepare(setOf(direction))
            val r = if (lines.size <= 1) active.translate(direction, source) else translateLines(active, direction, lines)
            val ms = clock() - t0
            // R10 comes before the output checks (policy §3), so a cut output that R12 then rejects is logged as cut too.
            if (r.unfinished) {
                log("R10_unfinished_output", direction, source, r, ms) {
                    put("source_ids", JsonArray(r.sourceIds.map { seg -> JsonArray(seg.map { JsonPrimitive(it) }) }))
                    // decode_steps/output_tokens next to the source ids show where the cap min(max_new_tokens, 2n + 20) fell.
                    put("details", JsonObject(r.details.mapValues { JsonPrimitive(it.value) }))
                }
            }
            when (val check = rules().checkOutput(source, r.text, direction)) {
                is OutputCheck.Invalid -> {
                    // A control token in the user's text never reaches the model as characters: name it, since
                    // "try again" cannot help (the rejection itself is unchanged).
                    val control = active.controlTokens.filter { source.contains(it) }.sortedBy { source.indexOf(it) }
                    val lostControl = check.missing.any { lit -> control.any { it.contains(lit.text) || lit.text.contains(it) } }
                    // Likewise a character inside the lost literal that the model reads as <unk> or as other characters
                    // (a URL ending in "/wiki/Müller", `a ≥ b`, `fetch(…)`).
                    val unreadable = TurnRunner.unwritableInLost(r, check)
                    log("R12_invalid_output", direction, source, r, ms) {
                        put("reason", check.reason)
                        put("missing", JsonArray(check.missing.map { JsonPrimitive("${it.kind.name}:${it.text}") }))
                        if (lostControl) put("control_tokens", JsonArray(control.map(::JsonPrimitive)))
                        if (unreadable.isNotEmpty()) put("unreadable", JsonArray(unreadable.map(::JsonPrimitive)))
                    }
                    val message = when {
                        lostControl -> TurnRunner.controlTokenMessage(control)
                        unreadable.isNotEmpty() -> TurnRunner.unreadableLiteralMessage(unreadable)
                        else -> TurnRunner.INVALID_OUTPUT
                    }
                    MtOutcome.Invalid(message, ms)
                }
                is OutputCheck.Valid -> {
                    if (check.checkTerms.isNotEmpty()) {
                        log("R08_check_terms", direction, source, r, ms) { put("terms", JsonArray(check.checkTerms.map(::JsonPrimitive))) }
                    }
                    val symbols = TextRules.symbolsToNote(source, r.unreadableContent, r.rewritten)
                    if (symbols.isNotEmpty()) {
                        log("R08_unreadable_symbols", direction, source, r, ms) { put("symbols", JsonArray(symbols.map(::JsonPrimitive))) }
                    }
                    val notes = listOfNotNull(
                        RuleNote.CHECK_TERMS.takeIf { check.checkTerms.isNotEmpty() },
                        RuleNote.UNREADABLE_SYMBOLS.takeIf { symbols.isNotEmpty() },
                        RuleNote.OUTPUT_UNFINISHED.takeIf { r.unfinished },
                        RuleNote.REPEATS_COLLAPSED.takeIf { r.repeatCleanupApplied },
                    )
                    MtOutcome.Ok(r.text, ms, notes, check.checkTerms)
                }
            }
        } catch (e: MtException) {
            MtOutcome.Failed(e.message ?: "Lỗi bộ dịch")
        } finally {
            watchdog.cancel()
        }
    }

    private suspend fun translateLines(translator: Translator, direction: Direction, lines: List<String>): TranslationResult {
        val parts = lines.map { translator.translate(direction, it) }
        val keys = parts.flatMap { it.details.keys }.toSet()
        return TranslationResult(
            parts.joinToString("\n") { it.text },
            keys.associateWith { k -> parts.sumOf { it.details[k] ?: 0L } },
            rawText = parts.joinToString("\n") { it.rawText ?: it.text },
            repeatCleanupApplied = parts.any { it.repeatCleanupApplied },
            sourceIds = parts.flatMap { it.sourceIds },
            // R10: one line cut by the length limit makes the whole translation possibly unfinished.
            unfinished = parts.any { it.unfinished },
            unreadable = parts.flatMap { it.unreadable }.distinct(),
            unreadableContent = parts.flatMap { it.unreadableContent }.distinct(),
            rewritten = parts.flatMap { it.rewritten }.distinct(),
        )
    }

    /** R06 "Vẫn dịch": the flag language_mismatch_overridden (policy: "ghi cờ … vào log test"). */
    suspend fun logOverride(text: String, direction: Direction, guess: String) = safely {
        ruleLog.append(
            base("R06_language_mismatch_overridden", direction, MtInputNormalizer.normalize(text)).plus(
                mapOf("language_guess" to JsonPrimitive(guess), "language_mismatch_overridden" to JsonPrimitive(true)),
            ).let(::JsonObject),
        )
    }

    /** The evidence log never decides a translation: a full or broken disk only loses the log entry. */
    private suspend fun safely(block: suspend () -> Unit) {
        try {
            block()
        } catch (e: CancellationException) {
            throw e
        } catch (e: Exception) {
            warn("rule log: ${e.message}")
        }
    }

    private suspend fun log(event: String, direction: Direction, source: String, r: TranslationResult, ms: Long, extra: JsonObjectBuilder.() -> Unit) = safely {
        val fields = buildJsonObject {
            put("output_raw", r.rawText ?: r.text)
            put("output", r.text)
            put("repeat_cleanup_applied", r.repeatCleanupApplied)
            put("unfinished", r.unfinished)
            // Engines that do not report these counters still give the ids of every segment.
            put("source_ids_count", r.details["input_tokens"] ?: r.sourceIds.takeIf { it.isNotEmpty() }?.sumOf { it.size }?.toLong() ?: -1)
            put("segment_count", r.details["segments"] ?: r.sourceIds.size.takeIf { it > 0 }?.toLong() ?: -1)
            put("mt_ms", ms)
            extra()
        }
        ruleLog.append(JsonObject(base(event, direction, source) + fields))
    }

    private suspend fun base(event: String, direction: Direction, source: String): Map<String, JsonElement> =
        buildJsonObject {
            put("event", event)
            put("direction", direction.id)
            put("input", source)
        } + facts(direction)
}
