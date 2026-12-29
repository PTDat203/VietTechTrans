package vn.viettechtrans.app.mt.glossary

import java.text.Normalizer
import vn.viettechtrans.app.mt.Lang

/**
 * Why a glossary match is not marked (underlined) in the translation (DR-12 §7.3). Core's lookup result is never
 * changed: every match stays in the lookup result and the trace, and the Dịch nhanh terms card lists it with this
 * reason; Hội thoại has no card and does not show it. This only decides how a match is shown.
 */
enum class Doubt {
    /**
     * The Core 9 handoff names the entry as possibly unsuitable (TIEP_NHAN_APP_PRODUCT.md §6: tệp → attachment,
     * resolution in the image sense, bản ghi → recording, vé/ticket defined as a travel or entry ticket).
     */
    CORE_CAVEAT,

    /**
     * An English word common in IT text whose glossary meaning is a transport sense: "platform" → "sân ga" (Station
     * area where passengers board trains), "transfer" → "chuyển tuyến" (Change from one transit service to another).
     * Marked, the note would give that sense to "the platform supports Android" or "file transfer". Named by the
     * project owner on 2026-12-20 after the evidence count (DR-12 §9: the two most frequent such marks); other
     * travel-sense entries stay marked.
     */
    NON_IT_SENSE,

    /**
     * A Vietnamese entry of one lower-case word ("lịch", "mục", "mã"). Vietnamese writes each syllable as a word and
     * Core's matcher treats a space as a word boundary, so the entry also matches a syllable of another word: "lịch"
     * in "lịch sử" or "du lịch", "mục" in "thư mục", "mã" in "mã hoá". The rule is "one lower-case word", so the
     * loanwords "email" and "micro" are not marked either (a known cost, DR-12 §7.3). Entries such as "GPS",
     * "Wi-Fi" or "check-in" are not lower-case words and stay marked.
     */
    SYLLABLE,
}

/**
 * A glossary match in a displayed translation, `text.substring(start, end)` (UTF-16 offsets into the whole text).
 * It is marked (underlined, tap to see the note) when [doubt] is null and it is not [covered].
 */
data class TermMark(
    val start: Int,
    val end: Int,
    val entry: GlossaryEntry,
    val doubt: Doubt?,
    /** A longer term that only the app knows is marked over this Core match ([TermLookup]); it stays in the trace. */
    val covered: Boolean = false,
    /** The app's longer explanation of the term (DR-13), shown under the definitions; empty: none. */
    val detail: String = "",
) {
    val marked: Boolean get() = doubt == null && !covered
}

/** The display policy of DR-12 §7.3: which glossary entries are marked in a translation. */
object TermDisplay {
    /** (language, term) of the entries the Core 9 handoff (§6) says may not fit; spelled as in bundle v50/r02. */
    val CORE_CAVEATS: Set<Pair<String, String>> = setOf(
        "vi" to "tệp",
        "en" to "resolution",
        "vi" to "bản ghi",
        "vi" to "vé",
        "en" to "ticket",
    )

    /** (language, term) of the entries listed for [Doubt.NON_IT_SENSE]; spelled as in bundle v50/r02. */
    val NON_IT_SENSES: Set<Pair<String, String>> = setOf(
        "en" to "platform",
        "en" to "transfer",
    )

    /** null: the entry is marked wherever Core's matcher finds it. */
    fun doubtOf(entry: GlossaryEntry): Doubt? = when {
        (entry.language to entry.term) in CORE_CAVEATS -> Doubt.CORE_CAVEAT
        (entry.language to entry.term) in NON_IT_SENSES -> Doubt.NON_IT_SENSE
        entry.language == "vi" && isLowerCaseWord(entry.term) -> Doubt.SYLLABLE
        else -> null
    }

    /** One word of lower-case letters only (no space, digit, hyphen or capital), after NFC. */
    internal fun isLowerCaseWord(term: String): Boolean {
        val t = Normalizer.normalize(term.trim(), Normalizer.Form.NFC)
        if (t.isEmpty()) return false
        var i = 0
        while (i < t.length) {
            val cp = t.codePointAt(i)
            if (!Character.isLetter(cp) || !Character.isLowerCase(cp)) return false
            i += Character.charCount(cp)
        }
        return true
    }
}

/**
 * Glossary terms of [language] in a displayed translation, for marking: Core's matcher ([Glossary.lookup]) on each
 * line on its own, so no term spans a line break, in reading order, with offsets into the whole [text]. A line is the
 * translation of one source line: usually one model output, but a line over 500 ids is several R09 segments joined by
 * a space, and a term can match across that join (docs/contracts/mt_package_v3.md §7, DR-12 §7.1).
 */
fun Glossary.marks(text: String, language: Lang): List<TermMark> {
    val out = ArrayList<TermMark>()
    var offset = 0
    for (line in text.split('\n')) {
        for (m in lookup(line, language)) out += TermMark(offset + m.start, offset + m.end, m.entry, TermDisplay.doubtOf(m.entry))
        offset += line.length + 1
    }
    return out
}

/**
 * The entries of [marks] for the terms card ([TermsFound]): each entry once, in reading order (forms of one app note,
 * "server" and "servers", count as one). A Core match under a longer marked term ([TermMark.covered]) is not listed.
 */
fun Glossary.termsFound(marks: List<TermMark>, max: Int): TermsFound? {
    val sure = marks.filter { it.marked }.map { it.entry }.distinctBy { if (it.fromApp) it.groups else it }
    val doubtful = marks.filter { !it.covered }.mapNotNull { m -> m.doubt?.let { DoubtfulTerm(m.entry, it) } }.distinct()
    if (sure.isEmpty() && doubtful.isEmpty()) return null
    return TermsFound(sure.take(max), sure.size - minOf(sure.size, max), label, complete, doubtful)
}

/**
 * One line of the query trace that Core asks for as proof that the app really queries the package (GLOSSARY.md
 * phase 2–4: request → B → package version/hash → entry key and position → translation/definitions → what is shown).
 * Written to logcat only when the tag is enabled (`adb shell setprop log.tag.VttGlossary DEBUG`), since it holds the
 * user's text.
 */
object GlossaryTrace {
    const val TAG = "VttGlossary"

    /**
     * The lookup of one translation: [request] names the translation ("dich#3": third result of Dịch nhanh, "turn#7":
     * conversation turn 7; "…/nguon": the source sentence of it, DR-13), [text] is the sentence as shown, "marked" / "listed:…" is the display policy
     * ([TermDisplay]), whatever the settings switch says.
     */
    fun lookup(glossary: Glossary, sha256: String, request: String, language: Lang, text: String, marks: List<TermMark>): String = buildString {
        append("lookup request=").append(request).append(" glossary=").append(glossary.label).append(" sha256=").append(sha256.take(12))
        append(" lang=").append(language.code).append(" B=").append(quote(text)).append(" matches=[")
        marks.forEachIndexed { i, m ->
            if (i > 0) append("; ")
            append(m.start).append('-').append(m.end).append(' ').append(m.entry.language).append(':').append(quote(m.entry.term))
            append(" -> ").append(quote(m.entry.translation))
            append(if (m.covered) " covered" else if (m.marked) " marked" else " listed:${m.doubt}")
            if (m.entry.fromApp) append(" app-note")
        }
        append(']')
    }

    /** A note opened by the user: the same [request] as its [lookup] line, and everything the note shows. */
    fun shown(glossary: Glossary, sha256: String, request: String, mark: TermMark, text: String): String =
        "shown request=$request glossary=${glossary.label} sha256=${sha256.take(12)} span=${mark.start}-${mark.end} " +
            "B[span]=${quote(text.substring(mark.start, mark.end))} entry=${mark.entry.language}:${quote(mark.entry.term)} " +
            "translation=${quote(mark.entry.translation)} definition_vi=${quote(mark.entry.definitionVi)} " +
            "definition_en=${quote(mark.entry.definitionEn)}" +
            (if (mark.entry.fromApp) " app-note" else "") + (if (mark.detail.isEmpty()) "" else " detail_vi=${quote(mark.detail)}")

    private fun quote(s: String) = "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"").replace("\n", "\\n") + "\""
}
