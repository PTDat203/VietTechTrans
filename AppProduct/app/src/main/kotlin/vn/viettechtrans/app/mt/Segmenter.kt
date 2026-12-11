package vn.viettechtrans.app.mt

/**
 * Policy R09 for inputs longer than a model's source limit (never truncate), shared by every engine (MarianEngine,
 * t5.T5Engine): split after . ! ? … ; : (or at a line break), pack as many sentences as fit per segment, split a
 * too-long sentence at spaces, never inside a protected range (URL, e-mail, code, literal). Only a single run without
 * any allowed break that is still too long ("a.a.a.…", 500 characters = 501 ids) is cut between characters, as the
 * last resort.
 *
 * [fits] tells whether a piece fits the model in one call (the engine's tokenizer, direction prefix and EOS included);
 * [protectedRanges] gives the ranges of the input that must not be split (TextRules.literals). Stateless.
 */
class Segmenter(
    private val fits: (String) -> Boolean,
    private val protectedRanges: (String) -> List<IntRange> = { emptyList() },
) {
    /** [text] itself when it fits, otherwise its segments in reading order (trimmed, none empty). */
    fun segment(text: String): List<String> {
        if (fits(text)) return listOf(text)
        val keep = protectedRanges(text)
        fun allowed(cut: IntRange) = keep.none { it.first < cut.last + 1 && cut.first <= it.last }
        val out = ArrayList<String>()
        var current = ""
        fun flush() {
            if (current.isNotBlank()) out += current.trim()
            current = ""
        }
        fun place(piece: String) {
            val candidate = if (current.isEmpty()) piece else "$current $piece"
            if (fits(candidate)) current = candidate else { flush(); current = piece }
        }
        for ((sentenceStart, sentence) in pieces(text, 0, text.length, SENTENCE_BREAK, ::allowed)) {
            if (fits(sentence)) { place(sentence); continue }
            flush()
            for ((_, word) in pieces(text, sentenceStart, sentenceStart + sentence.length, WHITESPACE, ::allowed)) {
                if (fits(word)) place(word) else { flush(); out += byCharacters(word) }
            }
        }
        flush()
        return out
    }

    /**
     * [text] between [from] and [to] cut at the matches of [breaks] that [ok] accepts (ranges in [text] coordinates);
     * each piece with its start offset in [text], trimmed, empty ones dropped.
     */
    private fun pieces(text: String, from: Int, to: Int, breaks: Regex, ok: (IntRange) -> Boolean): List<Pair<Int, String>> {
        val out = ArrayList<Pair<Int, String>>()
        var start = from
        fun emit(end: Int) {
            val raw = text.substring(start, end)
            val lead = raw.length - raw.trimStart().length
            val piece = raw.trim()
            if (piece.isNotEmpty()) out += (start + lead) to piece
        }
        for (m in breaks.findAll(text.substring(from, to))) {
            val cut = (m.range.first + from)..(m.range.last + from)
            if (!ok(cut)) continue
            emit(cut.first)
            start = cut.last + 1
        }
        emit(to)
        return out
    }

    /** Longest prefixes that fit, one after the other (binary search on the length). */
    private fun byCharacters(word: String): List<String> {
        val out = ArrayList<String>()
        var rest = word
        while (rest.isNotEmpty()) {
            if (fits(rest)) { out += rest; break }
            var lo = 1
            var hi = rest.length - 1
            while (lo < hi) {
                val mid = (lo + hi + 1) / 2
                if (fits(rest.substring(0, mid))) lo = mid else hi = mid - 1
            }
            // Do not split a surrogate pair.
            val cut = if (lo < rest.length && Character.isLowSurrogate(rest[lo]) && lo > 1) lo - 1 else lo
            out += rest.substring(0, cut)
            rest = rest.substring(cut)
        }
        return out
    }

    private companion object {
        /** The whitespace after a sentence end (or a line break): the cut removes it. */
        val SENTENCE_BREAK = Regex("(?<=[.!?…;:])\\s+|\\n+")
        val WHITESPACE = Regex("\\s+")
    }
}
