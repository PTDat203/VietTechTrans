package vn.viettechtrans.app.turn

import java.io.File
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.long
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import vn.viettechtrans.app.mt.Direction
import vn.viettechtrans.app.mt.Lang
import vn.viettechtrans.app.mt.TranslationResult
import vn.viettechtrans.app.mt.Translator
import vn.viettechtrans.app.mt.TranslatorInfo
import vn.viettechtrans.app.mt.TranslatorKind
import vn.viettechtrans.app.mt.TranslatorStatus
import vn.viettechtrans.app.mt.rules.RuleLexicon
import vn.viettechtrans.app.mt.rules.RuleLog
import vn.viettechtrans.app.mt.rules.RuleNote
import vn.viettechtrans.app.mt.rules.TextRules

/**
 * The translation step of a turn ([MtStep], what [TurnRunner.translate] runs) with a fake translator: policy R10 for
 * greedy packages (mt_package_v3.md §6) next to the R08/R11/R12 behavior that must not change, on the shipped lexicon.
 */
class TurnRunnerTest {
    @get:Rule
    val tmp = TemporaryFolder()

    private val rules = TextRules(RuleLexicon.parse(File("src/main/assets/${RuleLexicon.ASSET}").readText()))
    private val vi = Direction.VI_TO_EN
    private val en = Direction.EN_TO_VI
    private val warnings = ArrayList<String>()
    private val log by lazy { RuleLog(tmp.newFolder("mt_rules")) }

    private val packageFacts: Map<String, JsonElement> = mapOf(
        "package_id" to JsonPrimitive("vtt-core9-a10-test"),
        "package_version" to JsonPrimitive("2.0.0"),
        "manifest_sha256" to JsonPrimitive("a".repeat(64)),
        "model_sha256" to JsonPrimitive("b".repeat(64)),
    )

    /** Answers with [answer]; records the texts it was given. */
    private class FakeTranslator(
        override val controlTokens: Set<String> = emptySet(),
        private val answer: (String) -> TranslationResult,
    ) : Translator {
        val asked = ArrayList<String>()
        override val info = TranslatorInfo("fake", TranslatorKind.CORE_MT, "0", Direction.entries.toSet(), offlineEvidenceEligible = false)
        override val status: StateFlow<TranslatorStatus> = MutableStateFlow(TranslatorStatus.Ready)
        override suspend fun prepare(directions: Set<Direction>) = Unit
        override suspend fun translate(direction: Direction, text: String): TranslationResult = answer(text).also { asked += text }
        override fun release(directions: Set<Direction>) = Unit
        override fun close() = Unit
    }

    /** Every translation takes [MT_MS] on the fake clock. */
    private fun step(translator: Translator?): MtStep {
        var now = 1_000L
        return MtStep(
            translator = { translator },
            rules = { rules },
            ruleLog = log,
            facts = { packageFacts },
            clock = { now.also { now += MT_MS } },
            warn = { warnings += it },
        )
    }

    private fun translate(translator: Translator?, text: String, direction: Direction): MtOutcome =
        runBlocking { step(translator).translate(text, direction) }

    private fun logged(): List<JsonObject> =
        runBlocking { log.text() }.lines().filter { it.isNotBlank() }.map { Json.parseToJsonElement(it).jsonObject }

    private fun JsonObject.str(key: String) = getValue(key).jsonPrimitive.content
    private fun JsonObject.long(key: String) = getValue(key).jsonPrimitive.long
    private fun JsonObject.bool(key: String) = getValue(key).jsonPrimitive.boolean

    private fun ids(n: Int, from: Int = 100) = IntArray(n) { from + it }

    /** Package facts (policy §8) after event, direction and input, as every rule-log entry has them. */
    private fun assertBase(e: JsonObject, event: String, direction: Direction, input: String) {
        assertEquals(event, e.str("event"))
        assertEquals(direction.id, e.str("direction"))
        assertEquals(input, e.str("input"))
        packageFacts.forEach { (k, v) -> assertEquals(k, v, e.getValue(k)) }
        assertTrue(e.containsKey("time_utc"))
    }

    @Test
    fun unfinishedOutputIsShownAsGeneratedWithTheR10NoteAndLogged() {
        val source = "Tôi sẽ gửi báo cáo cho bạn vào sáng mai."
        val cut = "I will send the report to you in the"
        val fake = FakeTranslator {
            TranslationResult(
                cut,
                mapOf("input_tokens" to 14L, "segments" to 1L, "decode_steps" to 48L, "output_tokens" to 48L),
                rawText = cut,
                sourceIds = listOf(ids(14)),
                unfinished = true,
            )
        }
        val outcome = translate(fake, "  $source ", vi)
        // Never completed or edited: the text is exactly what the model generated.
        assertEquals(MtOutcome.Ok(cut, MT_MS, listOf(RuleNote.OUTPUT_UNFINISHED)), outcome)
        assertEquals(listOf(source), fake.asked)

        val e = logged().single()
        assertBase(e, "R10_unfinished_output", vi, source)
        assertEquals(cut, e.str("output"))
        assertEquals(cut, e.str("output_raw"))
        assertTrue(e.bool("unfinished"))
        assertFalse(e.bool("repeat_cleanup_applied"))
        assertEquals(14L, e.long("source_ids_count"))
        assertEquals(1L, e.long("segment_count"))
        assertEquals(MT_MS, e.long("mt_ms"))
        assertEquals(listOf(ids(14).toList()), e.getValue("source_ids").jsonArray.map { seg -> seg.jsonArray.map { it.jsonPrimitive.long.toInt() } })
        assertEquals(48L, e.getValue("details").jsonObject.long("decode_steps"))
        assertTrue(warnings.isEmpty())
    }

    @Test
    fun finishedOutputsKeepTheirOutcomeAndLog() {
        // No note and no log line, as before R10 existed.
        val done = FakeTranslator { TranslationResult("I will send you the report tomorrow morning.", sourceIds = listOf(ids(14))) }
        assertEquals(MtOutcome.Ok("I will send you the report tomorrow morning.", MT_MS), translate(done, "Tôi sẽ gửi báo cáo cho bạn vào sáng mai.", vi))
        assertTrue(logged().isEmpty())

        // R08 and R11 alone: the same notes, terms and log entry as before, the entry saying the output was finished.
        val lost = FakeTranslator {
            TranslationResult("I'm learning Vocabulary every day.", rawText = "I'm learning Vocabulary every every every every day.", repeatCleanupApplied = true)
        }
        val outcome = translate(lost, "Tôi đang học Javascript mỗi ngày.", vi)
        assertEquals(MtOutcome.Ok("I'm learning Vocabulary every day.", MT_MS, listOf(RuleNote.CHECK_TERMS, RuleNote.REPEATS_COLLAPSED), listOf("JavaScript")), outcome)
        val e = logged().single()
        assertBase(e, "R08_check_terms", vi, "Tôi đang học Javascript mỗi ngày.")
        assertFalse(e.bool("unfinished"))
        assertEquals(listOf("JavaScript"), e.getValue("terms").jsonArray.map { it.jsonPrimitive.content })
        assertFalse(e.containsKey("source_ids"))
        // No counters and no ids from the engine: unknown, as before.
        assertEquals(-1L, e.long("source_ids_count"))
        assertEquals(-1L, e.long("segment_count"))

        assertEquals(MtOutcome.NoTranslator, translate(null, "Xin chào", vi))
    }

    @Test
    fun r10NoteSitsBetweenR08AndR11() {
        val fake = FakeTranslator {
            TranslationResult(
                "I'm learning Vocabulary every",
                rawText = "I'm learning Vocabulary every every every every",
                repeatCleanupApplied = true,
                sourceIds = listOf(ids(12)),
                unfinished = true,
            )
        }
        val outcome = translate(fake, "Tôi đang học Javascript mỗi ngày.", vi)
        assertEquals(
            MtOutcome.Ok("I'm learning Vocabulary every", MT_MS, listOf(RuleNote.CHECK_TERMS, RuleNote.OUTPUT_UNFINISHED, RuleNote.REPEATS_COLLAPSED), listOf("JavaScript")),
            outcome,
        )
        assertEquals(listOf("R10_unfinished_output", "R08_check_terms"), logged().map { it.str("event") })
        assertTrue(logged().all { it.bool("unfinished") })
    }

    /** Dịch ảnh and typed lines are translated one by one: one cut line marks the whole translation. */
    @Test
    fun oneUnfinishedLineMarksTheWholeTranslation() {
        val answers = mapOf(
            "Software update" to TranslationResult("Cập nhật phần mềm", mapOf("input_tokens" to 5L, "segments" to 1L), sourceIds = listOf(ids(5))),
            "A new version is ready to install." to TranslationResult(
                "Phiên bản mới đã sẵn sàng để",
                mapOf("input_tokens" to 11L, "segments" to 1L),
                sourceIds = listOf(ids(11, from = 200)),
                unfinished = true,
            ),
        )
        val fake = FakeTranslator { answers.getValue(it) }
        val outcome = translate(fake, "Software update\n\nA new version is ready to install.", en)
        assertEquals(MtOutcome.Ok("Cập nhật phần mềm\nPhiên bản mới đã sẵn sàng để", MT_MS, listOf(RuleNote.OUTPUT_UNFINISHED)), outcome)

        val e = logged().single()
        assertBase(e, "R10_unfinished_output", en, "Software update\nA new version is ready to install.")
        assertEquals(16L, e.long("source_ids_count"))
        assertEquals(2L, e.long("segment_count"))
        assertEquals(listOf(5, 11), e.getValue("source_ids").jsonArray.map { it.jsonArray.size })

        // Every line finished: no note.
        val finished = FakeTranslator { answers.getValue(it).copy(unfinished = false) }
        assertEquals(
            MtOutcome.Ok("Cập nhật phần mềm\nPhiên bản mới đã sẵn sàng để", MT_MS),
            translate(finished, "Software update\nA new version is ready to install.", en),
        )
        assertEquals(1, logged().size)
    }

    /** R12 still rejects a cut output that lost a literal; the log has the cut (R10) and the rejection (R12). */
    @Test
    fun cutOutputThatLostALiteralIsStillRejectedByR12() {
        val source = "Xem hướng dẫn tại https://example.com/docs/install trước khi cài."
        val finished = FakeTranslator { TranslationResult("See the instructions at", sourceIds = listOf(ids(20))) }
        val unfinished = FakeTranslator { TranslationResult("See the instructions at", sourceIds = listOf(ids(20)), unfinished = true) }
        assertEquals(MtOutcome.Invalid(TurnRunner.INVALID_OUTPUT, MT_MS), translate(unfinished, source, vi))
        val (r10, r12) = logged()
        assertBase(r10, "R10_unfinished_output", vi, source)
        assertBase(r12, "R12_invalid_output", vi, source)
        assertEquals("lost_literal", r12.str("reason"))
        assertEquals(listOf("URL:https://example.com/docs/install"), r12.getValue("missing").jsonArray.map { it.jsonPrimitive.content })
        assertTrue(r12.bool("unfinished"))
        // Engines without the counters: taken from the source ids.
        assertEquals(20L, r12.long("source_ids_count"))
        assertEquals(1L, r12.long("segment_count"))

        // The same output when finished: only the R12 entry, as before.
        assertEquals(MtOutcome.Invalid(TurnRunner.INVALID_OUTPUT, MT_MS), translate(finished, source, vi))
        assertEquals(listOf("R10_unfinished_output", "R12_invalid_output", "R12_invalid_output"), logged().map { it.str("event") })
        assertFalse(logged().last().bool("unfinished"))
    }

    /**
     * A control token the user typed (here `<pad>`) reaches the model as a control id, never as characters, so the
     * output cannot keep it: R12 still rejects, but names the token instead of asking to try again.
     */
    @Test
    fun lostControlTokenIsNamedInTheR12Message() {
        val source = "Set the <pad> token id to 0 and the </s> id to 1."
        val answer = TranslationResult("Đặt id token thành 0 và id thành 1.", sourceIds = listOf(ids(18)))
        val t5Like = FakeTranslator(controlTokens = setOf("<pad>", "</s>", "<unk>", "<extra_id_0>")) { answer }
        val message = TurnRunner.controlTokenMessage(listOf("<pad>", "</s>"))
        assertEquals(MtOutcome.Invalid(message, MT_MS), translate(t5Like, source, en))
        assertTrue(message, message.contains("(<pad>, </s>)"))
        val e = logged().single()
        assertBase(e, "R12_invalid_output", en, source)
        assertEquals("lost_literal", e.str("reason"))
        assertEquals(listOf("<pad>", "</s>"), e.getValue("control_tokens").jsonArray.map { it.jsonPrimitive.content })

        // An engine without control tokens (or a lost literal that is not one): the usual message, no extra field.
        assertEquals(MtOutcome.Invalid(TurnRunner.INVALID_OUTPUT, MT_MS), translate(FakeTranslator { answer }, source, en))
        assertFalse(logged().last().containsKey("control_tokens"))
        val url = "Xem https://example.com/docs, không phải <unk>."
        val lostUrl = FakeTranslator(controlTokens = setOf("<unk>")) { TranslationResult("See the docs, not <unk>.", sourceIds = listOf(ids(9))) }
        assertEquals(MtOutcome.Invalid(TurnRunner.INVALID_OUTPUT, MT_MS), translate(lostUrl, url, vi))
    }

    /**
     * R08 addition: a character the model reads as `<unk>` silently leaves the output ("120µs" → "120s"), so the ones
     * that carry meaning get a note and a log entry; the output is shown as is. Dashes and emoji are not flagged.
     */
    @Test
    fun unreadableSymbolsAreFlaggedAndLoggedNotPatched() {
        val source = "Giá 500.000₫ mỗi tháng — rẻ!"
        val fake = FakeTranslator { TranslationResult("The price is 500,000 pounds per month cheap!", sourceIds = listOf(ids(14)), unreadable = listOf("₫", "—")) }
        assertEquals(
            MtOutcome.Ok("The price is 500,000 pounds per month cheap!", MT_MS, listOf(RuleNote.UNREADABLE_SYMBOLS)),
            translate(fake, source, vi),
        )
        assertEquals("R08", RuleNote.UNREADABLE_SYMBOLS.rule)
        val e = logged().single()
        assertBase(e, "R08_unreadable_symbols", vi, source)
        assertEquals(listOf("₫"), e.getValue("symbols").jsonArray.map { it.jsonPrimitive.content })
        assertEquals("The price is 500,000 pounds per month cheap!", e.str("output"))

        // Lost too, but the sentence keeps its meaning: no note, nothing logged.
        val dash = FakeTranslator { TranslationResult("Cảm ơn, hẹn gặp lại ngày mai", sourceIds = listOf(ids(8)), unreadable = listOf("—", "👍", "‘")) }
        assertEquals(MtOutcome.Ok("Cảm ơn, hẹn gặp lại ngày mai", MT_MS), translate(dash, "Thanks — see you tomorrow 👍", en))
        assertEquals(1, logged().size)

        // Every line counts; the note comes after R08's terms note and before R10/R11.
        val perLine = FakeTranslator { text ->
            TranslationResult(text.uppercase(), sourceIds = listOf(ids(6)), unfinished = text.startsWith("Nhiệt"), unreadable = listOf("€", "°", "℃").filter { text.contains(it) })
        }
        val ok = translate(perLine, "Giá 10€ hoặc 12℃\nNhiệt độ 25°C", vi) as MtOutcome.Ok
        assertEquals(listOf(RuleNote.UNREADABLE_SYMBOLS, RuleNote.OUTPUT_UNFINISHED), ok.notes)
        val e2 = logged().last { it.str("event") == "R08_unreadable_symbols" }
        assertEquals("Giá 10€ hoặc 12℃\nNhiệt độ 25°C", e2.str("input"))
        assertEquals(listOf("€", "℃", "°"), e2.getValue("symbols").jsonArray.map { it.jsonPrimitive.content })
    }

    /** R12: a lost literal that holds an unreadable character cannot come back by retrying, so the message names it. */
    @Test
    fun unreadableCharacterInALostLiteralIsNamedInTheR12Message() {
        val source = "Hãy kiểm tra `x ≥ 0` trước khi chạy."
        val fake = FakeTranslator { TranslationResult("Check `x 0` before running.", sourceIds = listOf(ids(15)), unreadable = listOf("≥")) }
        val message = TurnRunner.unreadableLiteralMessage(listOf("≥"))
        assertEquals(MtOutcome.Invalid(message, MT_MS), translate(fake, source, vi))
        assertTrue(message, message.contains("ký hiệu ≥ trong"))
        val e = logged().single()
        assertBase(e, "R12_invalid_output", vi, source)
        assertEquals(listOf("≥"), e.getValue("unreadable").jsonArray.map { it.jsonPrimitive.content })
        assertFalse(e.containsKey("control_tokens"))

        // An unreadable character elsewhere in the sentence: the usual R12 message.
        val other = FakeTranslator { TranslationResult("Check before running, 10 euros.", sourceIds = listOf(ids(15)), unreadable = listOf("€")) }
        assertEquals(MtOutcome.Invalid(TurnRunner.INVALID_OUTPUT, MT_MS), translate(other, "Hãy kiểm tra `x = 0` trước khi chạy, 10€.", vi))
        assertFalse(logged().last().containsKey("unreadable"))
    }

    /**
     * Marks that only change drawing (the keycap frame of 2️⃣, emoji style, ZWJ) are still `<unk>`: R08 ignores them since
     * the model reads the 2, but R12 names them, because no output can put them back into a literal.
     */
    @Test
    fun drawingMarksAreNamedByR12ButNotFlaggedByR08() {
        val keycap = "2\uFE0F\u20E3"
        val inCode = FakeTranslator {
            TranslationResult("Nhấn `2` để tiếp tục.", sourceIds = listOf(ids(12)), unreadable = listOf(keycap), unreadableContent = emptyList())
        }
        val message = TurnRunner.unreadableLiteralMessage(listOf(keycap))
        assertEquals(MtOutcome.Invalid(message, MT_MS), translate(inCode, "Press `$keycap` to continue.", en))
        assertEquals(listOf(keycap), logged().single().getValue("unreadable").jsonArray.map { it.jsonPrimitive.content })

        val inProse = FakeTranslator {
            TranslationResult("Step 2: drink some water.", sourceIds = listOf(ids(12)), unreadable = listOf(keycap), unreadableContent = emptyList())
        }
        assertEquals(MtOutcome.Ok("Step 2: drink some water.", MT_MS), translate(inProse, "Bước $keycap: uống một ít nước.", vi))
        assertEquals(1, logged().size)
    }

    /**
     * R12 also names a character the tokenizer reads as other characters ("…" as "..."): no output can write the literal
     * as typed. In prose it changes nothing, so R08 says nothing (it only notes a superscript after a number, see
     * [superscriptsReadAsDigitsAfterANumberAreFlagged]). An emoji value after "=" is named whole.
     */
    @Test
    fun rewrittenCharactersAndWholeValuesAreNamedByR12() {
        val source = "Hãy gọi `fetch(\u2026)` trước khi render."
        val fake = FakeTranslator {
            TranslationResult("Call `fetch(...)` before rendering.", sourceIds = listOf(ids(14)), rewritten = listOf("\u2026"))
        }
        assertEquals(MtOutcome.Invalid(TurnRunner.unreadableLiteralMessage(listOf("\u2026")), MT_MS), translate(fake, source, vi))
        assertEquals(listOf("\u2026"), logged().single().getValue("unreadable").jsonArray.map { it.jsonPrimitive.content })
        // Elsewhere in the sentence the same character changes nothing: the output is valid and has no note.
        val prose = FakeTranslator { TranslationResult("Wait... then run it.", sourceIds = listOf(ids(8)), rewritten = listOf("\u2026")) }
        assertEquals(MtOutcome.Ok("Wait... then run it.", MT_MS), translate(prose, "Đợi\u2026 rồi chạy.", vi))
        assertEquals(1, logged().size)

        val heart = "\u2764\uFE0F"
        val icon = FakeTranslator { TranslationResult("Run it with --icon= please.", sourceIds = listOf(ids(10)), unreadable = listOf(heart)) }
        assertEquals(MtOutcome.Invalid(TurnRunner.unreadableLiteralMessage(listOf(heart)), MT_MS), translate(icon, "Chạy với --icon=$heart nhé.", vi))
        assertEquals(listOf(heart), logged().last().getValue("unreadable").jsonArray.map { it.jsonPrimitive.content })
    }

    /** A character that draws nothing is spelled out in the R12 message, unless it only styles an emoji or a symbol. */
    @Test
    fun invisibleMarksAreSpelledOutInTheR12Message() {
        assertEquals("t (U+200D)", TurnRunner.shown("t\u200D"))
        assertEquals("1 (U+FE0E)", TurnRunner.shown("1\uFE0E"))
        assertEquals("a (U+034F)", TurnRunner.shown("a\u034F"))
        assertEquals("U+00AD", TurnRunner.shown("\u00AD"))
        assertEquals("U+200F", TurnRunner.shown("\u200F"))
        for (c in listOf("\u2764\uFE0F", "2\uFE0F\u20E3", "\uD83D\uDC68\u200D\uD83D\uDCBB", "\u2265", "\u00FC", "\u2026")) {
            assertEquals(c, TurnRunner.shown(c))
        }
        assertTrue(TurnRunner.unreadableLiteralMessage(listOf("t\u200D")).contains("ký hiệu t (U+200D) trong"))
        // Supplementary marks too: tags (hidden text in a pasted URL) and the variation selectors past U+FE0F.
        assertEquals("c (U+E0048 U+E0049)", TurnRunner.shown("c\uDB40\uDC48\uDB40\uDC49"))
        assertEquals("a (U+E0100)", TurnRunner.shown("a\uDB40\uDD00"))
        assertEquals("U+E0061", TurnRunner.shown("\uDB40\uDC61"))
        assertEquals("1 (U+FE0F)", TurnRunner.shown("1\uFE0F"))
        // The flag of England (a black flag and tags) and signs drawn as emoji by U+FE0F are shown as typed.
        val england = "\uD83C\uDFF4\uDB40\uDC67\uDB40\uDC62\uDB40\uDC65\uDB40\uDC6E\uDB40\uDC67\uDB40\uDC7F"
        for (c in listOf(england, "\u203C\uFE0F", "\u2049\uFE0F", "\u2139\uFE0F", "\u3030\uFE0F", "\u303D\uFE0F")) assertEquals(c, TurnRunner.shown(c))
        // A letter or an ASCII sign with such a mark still looks like a plain letter or sign; a keycap is an emoji.
        assertEquals("\u1EC7 (U+FE0F)", TurnRunner.shown("\u1EC7\uFE0F"))
        assertEquals("= (U+200D)", TurnRunner.shown("=\u200D"))
        assertEquals("+ (U+200C)", TurnRunner.shown("+\u200C"))
        assertEquals("#\uFE0F\u20E3", TurnRunner.shown("#\uFE0F\u20E3"))
        assertEquals("\u4E2D (U+FE0F)", TurnRunner.shown("\u4E2D\uFE0F"))
        // Blank letters and signs draw nothing either; a long hidden run is cut after four.
        assertEquals("U+3164", TurnRunner.shown("\u3164"))
        assertEquals("U+2800", TurnRunner.shown("\u2800"))
        val tags = (0xE0061..0xE0066).joinToString("") { String(Character.toChars(it)) }
        assertEquals("c (U+E0061 U+E0062 U+E0063 U+E0064 …)", TurnRunner.shown("c$tags"))
        // Right-to-left letters and Arabic-Indic digits are isolated, so the list keeps its order in the sentence.
        assertTrue(TurnRunner.unreadableLiteralMessage(listOf("\u05D0", "\u05D1")).contains("ký hiệu \u2068\u05D0\u2069, \u2068\u05D1\u2069 trong"))
        assertTrue(TurnRunner.unreadableLiteralMessage(listOf("\u0661", "\u0662")).contains("ký hiệu \u2068\u0661\u2069, \u2068\u0662\u2069 trong"))
    }

    /** R08 addition: a superscript after a number is read as a plain digit ("2³²" as "232"): noted and logged, not patched. */
    @Test
    fun superscriptsReadAsDigitsAfterANumberAreFlagged() {
        val source = "IPv4 có 2³² địa chỉ."
        val fake = FakeTranslator { TranslationResult("IPv4 has 232 addresses.", sourceIds = listOf(ids(12)), rewritten = listOf("³", "²")) }
        assertEquals(MtOutcome.Ok("IPv4 has 232 addresses.", MT_MS, listOf(RuleNote.UNREADABLE_SYMBOLS)), translate(fake, source, vi))
        val e = logged().single()
        assertBase(e, "R08_unreadable_symbols", vi, source)
        assertEquals(listOf("³", "²"), e.getValue("symbols").jsonArray.map { it.jsonPrimitive.content })
        // After a letter it is a unit: no note, nothing logged.
        val unit = FakeTranslator { TranslationResult("The apartment is 50m2.", sourceIds = listOf(ids(8)), rewritten = listOf("²")) }
        assertEquals(MtOutcome.Ok("The apartment is 50m2.", MT_MS), translate(unit, "Căn hộ 50m².", vi))
        assertEquals(1, logged().size)
    }

    /** Lines are translated one by one; the rewritten characters of every line reach R12. */
    @Test
    fun rewrittenCharactersOfEveryLineAreNamedByR12() {
        val fake = FakeTranslator { line ->
            if (line.contains("fetch")) {
                TranslationResult("Call `fetch(...)` afterwards.", sourceIds = listOf(ids(9)), rewritten = listOf("\u2026"))
            } else {
                TranslationResult("Step 1: install.", sourceIds = listOf(ids(6)))
            }
        }
        val outcome = translate(fake, "Bước 1: cài đặt.\nGọi `fetch(\u2026)` sau đó.", vi)
        assertEquals(MtOutcome.Invalid(TurnRunner.unreadableLiteralMessage(listOf("\u2026")), MT_MS), outcome)
        assertEquals(listOf("\u2026"), logged().single().getValue("unreadable").jsonArray.map { it.jsonPrimitive.content })
    }

    @Test
    fun overrideIsLoggedWithThePackageFacts() {
        runBlocking { step(null).logOverride("  Hello,   how are you? ", vi, "en_high") }
        val e = logged().single()
        assertBase(e, "R06_language_mismatch_overridden", vi, "Hello, how are you?")
        assertEquals("en_high", e.str("language_guess"))
        assertTrue(e.bool("language_mismatch_overridden"))
    }

    /** The note is a warning of R10 that reaches the message (typed, spoken or cut-off turn) and survives history. */
    @Test
    fun r10NoteReachesEveryMessageAndIsSavedByName() {
        val note = RuleNote.OUTPUT_UNFINISHED
        assertEquals("R10", note.rule)
        assertEquals("Bản dịch có thể chưa hết: mô hình dừng ở giới hạn độ dài trước khi kết thúc câu.", note.text)
        // History saves note names (ChatMessage.toStored) and reads them back with RuleNote.parse.
        assertEquals(listOf(note, RuleNote.CHECK_TERMS), RuleNote.parse(listOf("OUTPUT_UNFINISHED", "CHECK_TERMS")))

        val ok = MtOutcome.Ok("I will send the", MT_MS, listOf(note))
        val typed = reduce(ConvEvent.Typed(Party.A, "Tôi sẽ gửi báo cáo"), ConvEvent.Translated(1, ok))
        assertTrue(typed.contains(ConvEffect.SetTranslation(1, "I will send the", MessageStatus.OK, MT_MS, listOf(note))))
        val spoken = reduce(ConvEvent.Tap(Party.A), ConvEvent.ListenEnded(1, Heard.Text("Tôi sẽ gửi báo cáo")), ConvEvent.Translated(1, ok))
        assertTrue(spoken.contains(ConvEffect.SetTranslation(1, "I will send the", MessageStatus.OK, MT_MS, listOf(note))))
        assertTrue(spoken.contains(ConvEffect.Speak(1, 1, Lang.EN, "I will send the")))
        val cutOff = reduce(ConvEvent.Tap(Party.A), ConvEvent.Tap(Party.B), ConvEvent.ListenEnded(1, Heard.Text("Tôi sẽ gửi báo cáo")), ConvEvent.Translated(1, ok))
        assertTrue(cutOff.contains(ConvEffect.SetTranslation(1, "I will send the", MessageStatus.NOT_PLAYED, MT_MS, listOf(note))))
    }

    private fun reduce(vararg events: ConvEvent): List<ConvEffect> {
        var s = ConversationState()
        return events.flatMap { e -> ConversationReducer.reduce(s, e).let { (n, fx) -> s = n; fx } }
    }

    private companion object {
        const val MT_MS = 25L
    }
}
