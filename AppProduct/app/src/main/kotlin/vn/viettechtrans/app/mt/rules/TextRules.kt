package vn.viettechtrans.app.mt.rules

import java.text.BreakIterator
import java.text.Normalizer
import java.util.Locale
import vn.viettechtrans.app.mt.Direction
import vn.viettechtrans.app.mt.Lang
import vn.viettechtrans.app.mt.MtInputNormalizer

/**
 * A rule that fired on one message, shown on its bubble (policy R13: "cảnh báo rule đã kích hoạt") and saved with
 * it by name. [text] is the policy's wording where the policy gives one. The bubble and the result card show
 * R03 and R11 as information and every other note as a warning.
 */
enum class RuleNote(val rule: String, val text: String) {
    KEPT_LITERAL("R03", "Thuật ngữ/ký hiệu được giữ nguyên"),
    CONTEXT_TERM("R04", "Từ kỹ thuật ngắn có thể có nhiều nghĩa. Hãy nhập cả câu nếu cần dịch theo ngữ cảnh."),
    SHORT_INPUT("R05", "Nội dung rất ngắn; kết quả có thể thiếu ngữ cảnh"),
    LANGUAGE_UNCERTAIN("R06", "Không nhận ra rõ ngôn ngữ của câu; app dịch theo chiều bạn đã chọn."),
    LANGUAGE_OVERRIDDEN("R06", "Đã chọn \"Vẫn dịch\" dù ngôn ngữ có vẻ không khớp chiều dịch"),
    NO_DIACRITICS("R07", "Câu tiếng Việt không dấu có thể dịch sai. Hãy thêm dấu nếu có thể."),
    CHECK_TERMS("R08", "Cần kiểm tra thuật ngữ"),

    /**
     * R08 addition (2026-12-11): the source has a character the model reads as `<unk>` and that carries meaning
     * ([TextRules.unreadableSymbols]), so the output lost or changed it ("120µs" → "120s", "500.000₫" → "500.000 bảng"),
     * or a superscript after a number that it reads as a plain digit ([TextRules.rewrittenNumbers]: "2³²" → "232").
     * The output is shown as is; the rule log has the characters.
     */
    UNREADABLE_SYMBOLS(
        "R08",
        "Câu có ký hiệu mô hình dịch không đọc được hoặc đọc sai (tiền tệ, dấu toán, số mũ như 2³², đơn vị như °C, µs, " +
            "hay chữ nước ngoài như ü): bản dịch có thể mất hoặc đổi ký hiệu đó. Hãy kiểm tra lại, hoặc viết bằng chữ.",
    ),

    /**
     * Greedy packages (mt_package_v3.md §6): the length limit stopped the model before EOS, so the output may be cut
     * short. Nothing completes or trims it (Core 9 handoff §4: show the unfinished state); R11 still collapses repeats in
     * it like in any output, and then both notes are shown.
     */
    OUTPUT_UNFINISHED("R10", "Bản dịch có thể chưa hết: mô hình dừng ở giới hạn độ dài trước khi kết thúc câu."),
    REPEATS_COLLAPSED("R11", "Đã gộp cụm từ lặp trong bản dịch"),
    ;

    companion object {
        fun parse(names: List<String>): List<RuleNote> = names.mapNotNull { n -> entries.firstOrNull { it.name == n } }
    }
}

/** What to do with a typed message (policy order R01 → R07). */
sealed interface InputDecision {
    /** Text after R01. */
    val text: String

    /** R02: nothing left after normalization. */
    data class Empty(override val text: String) : InputDecision

    /** R02: more than [TextRules.MAX_CHARS] displayed characters; sending is locked, the text is kept. */
    data class TooLong(override val text: String, val length: Int) : InputDecision

    /** R03/R04: shown as typed, the model is not called. */
    data class Keep(override val text: String, val note: RuleNote, val literal: LiteralKind? = null) : InputDecision

    /** R06: the text looks like the other language; ask before sending ("Đổi sang …" or "Vẫn dịch"). */
    data class Mismatch(override val text: String, val guess: LangGuess, val suggested: Direction) : InputDecision

    /** Call the model; [notes] are the input warnings (R05 short input, R06 uncertain/overridden, R07). */
    data class Translate(override val text: String, val notes: List<RuleNote>, val guess: LangGuess) : InputDecision
}

/** Result of the output checks of one translation (R08, R12). */
sealed interface OutputCheck {
    /** [checkTerms]: lexicon terms of the source that the output lost (R08); the output is still shown as is. */
    data class Valid(val checkTerms: List<String>) : OutputCheck

    /** R12: empty output, or an invariant literal of the source (URL, email, code, HTTP status, path) is missing. */
    data class Invalid(val reason: String, val missing: List<Literal>) : OutputCheck
}

/**
 * The text-input rules of docs/contracts/mt_app_rule_policy_v1.md (R01–R08, R12), around the model and never inside it:
 * no rule changes the model, its generation settings or a translation.
 */
class TextRules(val lexicon: RuleLexicon) {
    val literals = TechLiterals(lexicon)
    val languages = LanguageGuesser(literals)

    /**
     * R01 → R07 for [raw] typed for [direction]. [override]: the user already answered "Vẫn dịch" to the R06 question;
     * [skipMismatch]: the user switched direction from that question (do not ask again).
     */
    fun decide(raw: String, direction: Direction, override: Boolean = false, skipMismatch: Boolean = false): InputDecision {
        val text = MtInputNormalizer.normalize(raw) // R01
        val length = displayLength(text)
        if (length == 0) return InputDecision.Empty(text) // R02
        if (length > MAX_CHARS) return InputDecision.TooLong(text, length)

        literals.whole(text)?.let { return InputDecision.Keep(text, RuleNote.KEPT_LITERAL, it) } // R03
        if (lexicon.isContextTerm(text)) return InputDecision.Keep(text, RuleNote.CONTEXT_TERM) // R04

        val english = direction.source == Lang.EN
        if (lexicon.isDialogueWord(text, direction)) return InputDecision.Translate(text, emptyList(), if (english) LangGuess.EN_HIGH else LangGuess.VI_HIGH) // R05
        val notes = ArrayList<RuleNote>()
        // "Một từ": one token of word length; a 500-character run without spaces is not "rất ngắn".
        val bare = SimplePunctuation.trim(text)
        val oneWord = bare.split(SPACES).count { it.isNotEmpty() } == 1 && displayLength(bare) <= SHORT_WORD_MAX
        if (oneWord) notes += RuleNote.SHORT_INPUT

        // R06: a dialogue word of the other direction is clear evidence too ("thanks" typed as Vietnamese).
        val evidence = languages.evidence(text)
        val guess = if (lexicon.isDialogueWord(text, direction.reverse)) {
            if (english) LangGuess.VI_HIGH else LangGuess.EN_HIGH
        } else {
            languages.guess(evidence)
        }
        val mismatch = english && guess == LangGuess.VI_HIGH || !english && guess == LangGuess.EN_HIGH
        when {
            mismatch && override -> notes += RuleNote.LANGUAGE_OVERRIDDEN
            mismatch && !skipMismatch -> return InputDecision.Mismatch(text, guess, direction.reverse)
            guess == LangGuess.UNCERTAIN && !oneWord && languages.hintsOtherLanguage(evidence, english) -> notes += RuleNote.LANGUAGE_UNCERTAIN
        }
        if (!english && languages.unaccentedVietnamese(text)) notes += RuleNote.NO_DIACRITICS // R07
        return InputDecision.Translate(text, notes, guess)
    }

    /**
     * R12 then R08 on the translation [output] of [source] (both as given to / returned by the model). Applied to
     * every translation, typed or spoken: it only rejects structurally broken output and flags lost terms.
     */
    fun checkOutput(source: String, output: String, direction: Direction): OutputCheck {
        if (output.isBlank()) return OutputCheck.Invalid("empty_output", emptyList())
        val missing = literals.spans(source).filter { it.kind.invariant && !invariantPresent(it, source, output) }
        if (missing.isNotEmpty()) return OutputCheck.Invalid("lost_literal", missing)
        val english = direction.source == Lang.EN
        val lost = lexicon.find(source).map { it.term }.distinct().filter { !termPresent(it, output) }.toMutableList()
        // An English IT word inside a Vietnamese sentence should reach the English output (inflected or not): the policy's
        // own R08 case is "staging" turning into "stash". In EN→VI such a word may be translated, so it is not checked.
        if (!english) {
            lexicon.findContext(source).filter { !inflectedPresent(it, output) }.forEach { if (it !in lost) lost += it }
        }
        return OutputCheck.Valid(lost)
    }

    /**
     * URL, e-mail and path must appear exactly (a space breaks them) and code with the same characters (it may only gain
     * or lose spaces: "f()" = "f ()", which the model writes systematically), each standing whole ([wholeIn]):
     * "192.168.1.100" does not hold "192.168.1.10", nor "--port=8080" hold "--port=80". What the source itself has glued
     * to the literal may stay glued ([glued]), so an output that keeps the source as typed never loses a literal of it;
     * code may also lose the spaces around it ("Name=ExternalTaskbar" still holds the "Name=External" of
     * "Name=External Taskbar"). An HTTP status must be the same 3-digit number; only more digits make another one
     * ("504" → "5040"), a letter does not ("504s"), nor digits the source has glued to it ("HTTP/1.1404").
     */
    private fun invariantPresent(l: Literal, source: String, output: String): Boolean {
        if (l.kind == LiteralKind.HTTP_STATUS) {
            // No status pattern ends before a digit, so only digits glued before it can be the source's own.
            val pre = source.substring(0, l.start).takeLastWhile { Character.getType(it).toByte() in NUMBER_TYPES }
            val head = if (pre.isEmpty()) "(?<![\\p{N}])" else "(?:(?<![\\p{N}])${Regex.escape(pre)}|(?<![\\p{N}]))"
            return Regex(head + Regex.escape(l.text) + "(?![\\p{N}])").containsMatchIn(output)
        }
        val code = l.kind == LiteralKind.CODE
        val text = if (code) squash(l.text) else l.text
        val body = if (code) text.codePoints().toArray().joinToString(GAP) { "\\x{${Integer.toHexString(it)}}" } else Regex.escape(text)
        return wholeIn(
            output, text, body,
            periods = !code,
            // A host name may change case ("Google.com" → "google.com"); a space still breaks it.
            ignoreCase = l.kind == LiteralKind.URL || l.kind == LiteralKind.EMAIL,
            before = glued(source, l.start, back = true, periods = !code, spaces = code),
            after = glued(source, l.end, back = false, periods = !code, spaces = code),
        )
    }

    /**
     * Whether [body] (the pattern of [text]) matches in [output] without running on into more of a word: where [text]
     * starts with a letter, digit or "_", none may come right before it (nor, with [periods], one and a period) other
     * than [before]; where it ends with one, none, nor a combining mark, may come right after it (nor, with [periods], a
     * period and one) other than all of [after]. So "10.0.0.25", "mr.dat@example.com", "example.com.vn" and "desktop2"
     * do not hold "10.0.0.2", "dat@example.com", "example.com" and "desktop" (typed with a space after them); a sentence
     * period, a comma, a quote or a port after it still may ("192.168.1.10.", "example.com:8080").
     */
    private fun wholeIn(output: String, text: String, body: String, periods: Boolean, ignoreCase: Boolean, before: String, after: String): Boolean {
        if (text.isEmpty()) return true
        val noneBefore = if (periods) "(?<![$WORD]|[$WORD]\\.)" else "(?<![$WORD])"
        val noneAfter = if (periods) "(?![$WORD\\p{M}]|\\.[$WORD])" else "(?![$WORD\\p{M}])"
        val head = when {
            !wordChar(text.codePointAt(0)) -> ""
            before.isEmpty() -> noneBefore
            else -> "(?:$noneBefore${Regex.escape(before)}|$noneBefore)"
        }
        val tail = when {
            !wordChar(text.codePointBefore(text.length)) -> ""
            after.isEmpty() -> noneAfter
            else -> "(?:${Regex.escape(after)})?$noneAfter"
        }
        return Regex(head + body + tail, if (ignoreCase) setOf(RegexOption.IGNORE_CASE) else emptySet()).containsMatchIn(output)
    }

    /**
     * What [source] has glued to a literal that ends (with [back]: starts) at [at] that [wholeIn] would take as more of
     * it: letters, digits, "_" and marks, with [periods] also a period between them ("s", ".vn", ".dev.yml"); with
     * [spaces], after the spaces there (code may lose them: "Taskbar" of "Name=External Taskbar"). "" when none.
     */
    private fun glued(source: String, at: Int, back: Boolean, periods: Boolean, spaces: Boolean): String {
        var i = at
        if (spaces) {
            if (back) while (i > 0 && source[i - 1].isWhitespace()) i-- else while (i < source.length && source[i].isWhitespace()) i++
        }
        val from = i
        while (true) {
            if (back) {
                if (i == 0) break
                val cp = source.codePointBefore(i)
                if (wordOrMark(cp)) i -= Character.charCount(cp)
                else if (periods && cp == '.'.code && i > 1 && wordOrMark(source.codePointBefore(i - 1))) i--
                else break
            } else {
                if (i == source.length) break
                val cp = source.codePointAt(i)
                if (wordOrMark(cp)) i += Character.charCount(cp)
                else if (periods && cp == '.'.code && i + 1 < source.length && wordChar(source.codePointAt(i + 1))) i++
                else break
            }
        }
        return if (back) source.substring(i, from) else source.substring(from, i)
    }

    private fun wordChar(cp: Int) = cp == '_'.code || Character.isLetter(cp) || Character.getType(cp).toByte() in NUMBER_TYPES

    private fun wordOrMark(cp: Int) = wordChar(cp) || Character.getType(cp).toByte() in MARK_TYPES

    private fun squash(s: String) = s.filterNot { it.isWhitespace() }

    /**
     * [term] (a lowercase context word or phrase) with an English ending of its last word, so inflections and the usual
     * compounds count (commit → committed, log → logged, merge → merging, web → website for "trang web"), but another
     * word does not ("log" is not "login").
     */
    private fun inflectedPresent(term: String, output: String): Boolean {
        val words = term.split(' ')
        val last = words.last()
        val forms = buildList {
            add(Regex.escape(last) + "(?:s|es|ed|d|ing|er|ers|'s|’s|site|sites|page|pages|hook|hooks|server|app|apps)?")
            add(Regex.escape(last + last.last()) + "(?:ed|ing|er|ers)")
            if (last.endsWith("e")) add(Regex.escape(last.dropLast(1)) + "(?:ing|ed|ion|er|ers)")
            if (last.endsWith("y")) add(Regex.escape(last.dropLast(1)) + "(?:ies|ied)")
        }
        val head = words.dropLast(1).joinToString("") { Regex.escape(it) + "[\\s-]+" }
        return Regex("(?<![\\p{L}\\p{N}_])$head(?:${forms.joinToString("|")})(?![\\p{L}\\p{N}_])", RegexOption.IGNORE_CASE).containsMatchIn(output)
    }

    /**
     * A lexicon term is kept when it appears case-insensitively on word boundaries; a space or hyphen may come and go
     * inside it ("WiFi" = "Wi-Fi", "CI/CD" = "CI / CD", "Node.js" = "Node. js", "React Native" = "React-Native").
     */
    private fun termPresent(term: String, output: String): Boolean {
        val pattern = buildString {
            append("(?<![\\p{L}\\p{N}_])")
            term.forEachIndexed { i, c ->
                if (i > 0) append(if (c in ".-/+#" || term[i - 1] in ".-/+#") "\\s?" else "[\\s-]?")
                if (c == ' ' || c == '-') append("[\\s-]?") else append(Regex.escape(c.toString()))
            }
            // Plural, possessive or verb endings ("APIs", "Docker's", "Dockerized") still keep the term.
            append("(?:s|es|'s|’s|ed|ing|ized|izing)?(?![\\p{L}\\p{N}_])")
        }
        return Regex(pattern, RegexOption.IGNORE_CASE).containsMatchIn(output)
    }

    companion object {
        /** R02. */
        const val MAX_CHARS = 500

        /**
         * R09: source ids per model call, for every package: below the 512 positions of Marian (v2) and within the
         * 605 source ids Core evaluated Student v2 on (v3, mt_package_v3.md §3).
         */
        const val MAX_SOURCE_IDS = 500

        /** R05 "một từ": a single token of at most this many displayed characters. */
        const val SHORT_WORD_MAX = 40

        private val SPACES = Regex("\\s+")

        /**
         * R02 count: displayed characters (extended grapheme clusters: an emoji, "ế" or a flag is one) of the text
         * after R01. The input box counter uses the same function.
         */
        fun displayLength(normalized: String): Int {
            if (normalized.isEmpty()) return 0
            val it = BreakIterator.getCharacterInstance()
            it.setText(normalized)
            var n = 0
            while (it.next() != BreakIterator.DONE) n++
            return n
        }

        /** Counter of an input box: R01 then the R02 count. */
        fun typedLength(raw: String): Int = displayLength(MtInputNormalizer.normalize(raw))

        /**
         * R08 addition: the characters among [unreadable] (TranslationResult.unreadableContent) whose loss changes what the
         * sentence says: letters, digits, currency and math signs, and the unit marks ° ′ ″ ‴ ‰ ‱ ℃ ℉. Dashes, quotes,
         * bullets and emoji are lost too but the sentence keeps its meaning, so they are not flagged: on the Phase 03
         * Validation sources (Core 9 tokenizer) 2,4 % of the rows hold an unreadable character, mostly — ‘ « »
         * (DR-11 §9). An emoji that is also a math sign (◽ ◾, and ↔️ ⤴️ ◻️ written with the emoji style mark U+FE0F)
         * counts as an emoji; ↔ written as text still counts as a sign.
         */
        fun unreadableSymbols(unreadable: List<String>): List<String> = unreadable.filter { cluster ->
            if (cluster.any { it == '\uFE0F' || it == '\u25FD' || it == '\u25FE' }) return@filter false
            var k = 0
            var meaningful = false
            while (k < cluster.length && !meaningful) {
                val cp = cluster.codePointAt(k)
                meaningful = cp in UNIT_MARKS || Character.getType(cp).toByte() in MEANINGFUL_TYPES
                k += Character.charCount(cp)
            }
            meaningful
        }

        /**
         * R08 addition: the characters among [rewritten] (TranslationResult.rewritten) that the model reads as plain digits
         * or letters where that changes a number: a superscript or subscript right after a digit or ")", or after a run of
         * them that starts there ("2³²" is read as "232", "10⁹" as "109", "2ⁿ" as "2n", "(n+1)²" as "(n+1)2"). After a
         * letter it is a unit or a formula that keeps its meaning ("50m²" read as "50m2", "CO₂" as "CO2"): not flagged.
         */
        fun rewrittenNumbers(source: String, rewritten: List<String>): List<String> = rewritten.filter { cluster ->
            if (cluster.isEmpty() || !superOrSub(cluster.codePointAt(0))) return@filter false
            var at = source.indexOf(cluster)
            while (at >= 0) {
                if (afterNumber(source, at)) return@filter true
                at = source.indexOf(cluster, at + cluster.length)
            }
            false
        }

        /** The R08 addition for one translation of [source]: [unreadableSymbols] and [rewrittenNumbers], distinct. */
        fun symbolsToNote(source: String, unreadableContent: List<String>, rewritten: List<String>): List<String> =
            (unreadableSymbols(unreadableContent) + rewrittenNumbers(source, rewritten)).distinct()

        /**
         * Whether the superscript or subscript at [at], in a run of them, follows a number: a digit, or a ")" right after
         * a digit ("(n+1)²", "(1010)₂"; not the formula "Ca(OH)₂" or "(NH₄)₂SO₄", nor "(a+b)²", like "x²"). A run after
         * a digit that spells an English ordinal ending ("1ˢᵗ", "2ⁿᵈ", "3ʳᵈ", "4ᵗʰ") is read as "2nd": not a number.
         */
        private fun afterNumber(source: String, at: Int): Boolean {
            val start = runStart(source, at)
            if (start == 0) return false
            val cp = source.codePointBefore(start)
            if (cp == ')'.code) {
                val inner = runStart(source, start - 1)
                return inner > 0 && Character.isDigit(source.codePointBefore(inner))
            }
            if (!Character.isDigit(cp)) return false
            var end = at
            while (end < source.length && superOrSub(source.codePointAt(end))) end += Character.charCount(source.codePointAt(end))
            val run = Normalizer.normalize(source.substring(start, end), Normalizer.Form.NFKC).lowercase(Locale.ROOT)
            return run !in ORDINAL_ENDINGS
        }

        /** Where the run of superscripts and subscripts that ends at [end] starts ([end] itself when there is none). */
        private fun runStart(source: String, end: Int): Int {
            var i = end
            while (i > 0 && superOrSub(source.codePointBefore(i))) i -= Character.charCount(source.codePointBefore(i))
            return i
        }

        /**
         * A superscript or subscript digit, sign or letter: a character with a <super> or <sub> compatibility mapping
         * (¹ ² ³, ⁰…⁹ ⁿ ₀…₉, ˣ ʰ ᵏ ᵈ ᵢ ⱼ …), but not the ordinal signs ª º nor the raised signs ℠ ™ 🅪 🅫 🅬.
         */
        private fun superOrSub(cp: Int): Boolean = cp == 0xB9 || cp == 0xB2 || cp == 0xB3 || SUPER_OR_SUB.any { cp in it }

        private val SUPER_OR_SUB = listOf(
            0x02B0..0x02B8, 0x02E0..0x02E4, 0x10FC..0x10FC, 0x1D2C..0x1D6A, 0x1D78..0x1D78, 0x1D9B..0x1DBF, 0x2070..0x209F,
            0x2C7C..0x2C7D, 0x2D6F..0x2D6F, 0x3192..0x319F, 0xA69C..0xA69D, 0xA770..0xA770, 0xA7F2..0xA7F4, 0xA7F8..0xA7F9,
            0xAB5C..0xAB5F, 0xAB69..0xAB69, 0x10781..0x107BA, 0x1E030..0x1E06D,
        )

        private val ORDINAL_ENDINGS = setOf("st", "nd", "rd", "th")

        /** The pattern between two characters of a code literal ([invariantPresent]): any run of what [squash] drops. */
        private const val GAP = "[\\x{9}-\\x{D}\\x{1C}-\\x{1F}\\p{Z}]*"

        private const val WORD = "\\p{L}\\p{N}_"

        private val NUMBER_TYPES = setOf(Character.DECIMAL_DIGIT_NUMBER, Character.LETTER_NUMBER, Character.OTHER_NUMBER)

        private val MARK_TYPES = setOf(Character.NON_SPACING_MARK, Character.COMBINING_SPACING_MARK, Character.ENCLOSING_MARK)

        private val UNIT_MARKS = "°′″‴‰‱℃℉".codePoints().toArray().toSet()

        private val MEANINGFUL_TYPES = setOf(
            Character.UPPERCASE_LETTER, Character.LOWERCASE_LETTER, Character.TITLECASE_LETTER, Character.MODIFIER_LETTER,
            Character.OTHER_LETTER, Character.DECIMAL_DIGIT_NUMBER, Character.LETTER_NUMBER, Character.OTHER_NUMBER,
            Character.CURRENCY_SYMBOL, Character.MATH_SYMBOL,
        )
    }
}
