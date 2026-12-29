package vn.viettechtrans.app.mt.glossary

import java.text.Normalizer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import vn.viettechtrans.app.mt.Lang

/**
 * The app's own IT term notes (DR-13), `assets/text/it_term_notes_v1.json`: common terms Core's temporary glossary lacks
 * ("server", "database"), their loanword forms in Vietnamese text ("token", "cache"), and a longer Vietnamese
 * explanation than Core's 8-word definitions. Written by the app, never mixed into Core's file, and named as the app's
 * in the note. Display only, like the glossary: it never reaches the translation.
 */
class AppTerms private constructor(val version: Int, private val notes: List<Note>) {
    /** Every form as an entry of the matcher, so both sources are matched by the same rules ([Glossary.lookup]). */
    private val matcher: Glossary = Glossary.of(notes.flatMap { n -> n.forms(Lang.EN) + n.forms(Lang.VI) }, version = version)

    private val byForm: Map<String, Note> = notes.flatMap { n -> (n.en + n.vi).map { formKey(it) to n } }.toMap()

    private val exact: Set<String> = notes.flatMap { it.exactCase }.toSet()

    /** The `not_in` phrases of Vietnamese text, for the same matcher; null: none. */
    private val excluded: Glossary? = notes.flatMap { n -> n.notIn.map { GlossaryEntry(Lang.VI.code, it, it) } }.takeIf { it.isNotEmpty() }?.let { Glossary.of(it) }

    /** Number of terms (a term with its plural, loanword and Vietnamese forms counts once). */
    val size: Int get() = notes.size

    /**
     * The app's forms of [language] in one line. An `exact_case` form ("AI", "LAN") must be written with those capitals:
     * "ai" and "lan" are Vietnamese words. A match inside a `not_in` phrase is dropped: "học máy" in "khoa học máy tính"
     * (computer science) is not machine learning.
     */
    internal fun lookup(line: String, language: Lang): List<GlossaryMatch> {
        val phrases = excluded?.lookup(line, language).orEmpty()
        return matcher.lookup(line, language).filter { m ->
            phrases.none { it.start <= m.start && m.end <= it.end } &&
                (m.entry.term !in exact || Normalizer.normalize(line.substring(m.start, m.end), Normalizer.Form.NFC) == m.entry.term)
        }
    }

    /** The longer explanation of [term] (any form, either language); empty when the app has none. */
    fun detailOf(term: String): String = byForm[formKey(term)]?.detailVi.orEmpty()

    @Serializable
    private class Note(
        val id: String,
        /** Forms in English text; the first is the one shown as the translation of a Vietnamese form. */
        val en: List<String>,
        /** Forms in Vietnamese text, loanwords included; the first is the preferred Vietnamese word. */
        val vi: List<String>,
        @SerialName("exact_case") val exactCase: List<String> = emptyList(),
        /** Vietnamese phrases that contain a form by accident of the syllable boundaries. */
        @SerialName("not_in") val notIn: List<String> = emptyList(),
        @SerialName("definition_en") val definitionEn: String,
        @SerialName("definition_vi") val definitionVi: String,
        @SerialName("detail_vi") val detailVi: String,
    ) {
        fun forms(language: Lang): List<GlossaryEntry> = (if (language == Lang.EN) en else vi).map { form ->
            GlossaryEntry(language.code, form, translationOf(form, language), definitionEn, definitionVi, listOf(GROUP, id))
        }

        /** "server" in Vietnamese text explains itself as "máy chủ", not as the English "server" it already is. */
        private fun translationOf(form: String, language: Lang): String {
            if (language == Lang.EN) return vi.first()
            val english = en.first()
            return if (formKey(english) != formKey(form)) english else vi.firstOrNull { formKey(it) != formKey(form) } ?: english
        }
    }

    @Serializable
    private class File(@SerialName("schema_version") val schemaVersion: Int, val kind: String, val version: Int, val entries: List<Note>)

    companion object {
        const val ASSET = "text/it_term_notes_v1.json"
        const val SCHEMA_VERSION = 1
        const val KIND = "app-term-notes"

        /** First of [GlossaryEntry.groups] of the app's entries; the second is the note id. Core never uses it. */
        const val GROUP = "app"

        private val json = Json { ignoreUnknownKeys = true }

        /** Throws [IllegalArgumentException] (also for malformed JSON) when [text] is not a valid notes file. */
        fun parse(text: String): AppTerms {
            val file = json.decodeFromString(File.serializer(), text)
            require(file.schemaVersion == SCHEMA_VERSION) { "term notes schema_version ${file.schemaVersion}" }
            require(file.kind == KIND) { "term notes kind ${file.kind}" }
            require(file.entries.map { it.id }.toSet().size == file.entries.size) { "term notes: duplicate id" }
            for (n in file.entries) {
                require(n.en.isNotEmpty() && n.vi.isNotEmpty()) { "term notes ${n.id}: a language has no form" }
                require((n.en + n.vi + n.notIn + n.definitionEn + n.definitionVi + n.detailVi).none { it.isBlank() || it != it.trim() }) { "term notes ${n.id}: blank text" }
            }
            for (forms in listOf(file.entries.flatMap { it.en }, file.entries.flatMap { it.vi })) {
                val repeated = forms.groupBy { formKey(it) }.filterValues { it.size > 1 }.values.flatten()
                require(repeated.isEmpty()) { "term notes: repeated forms $repeated" }
            }
            return AppTerms(file.version, file.entries)
        }
    }
}

/** The entry comes from the app's own notes ([AppTerms]), not from Core's glossary. */
val GlossaryEntry.fromApp: Boolean get() = groups.firstOrNull() == AppTerms.GROUP

/** What the matcher compares: [text] folded by cluster (NFC, case, whitespace). */
internal fun formKey(text: String): String = fold(text).let { String(it.cps, 0, it.size) }

/**
 * Everything a displayed sentence is looked up in (DR-13): Core's glossary by the rules of DR-12, then two additions
 * that only the app makes:
 *  - in Vietnamese text, Core's English entries whose translation is the same word ("token", "API", "metadata"):
 *    Core itself says Vietnamese keeps the word, but has no Vietnamese entry for most of them;
 *  - the app's own [notes]; null: none (the file could not be read).
 */
class TermLookup(val core: Glossary, val notes: AppTerms? = null) {
    private val loanwords: Glossary? = core.entries
        .filter { it.language == "en" && formKey(it.term) == formKey(it.translation) }
        .takeIf { it.isNotEmpty() }
        ?.let { Glossary.of(it) }

    /**
     * The terms of [text] in reading order. Every match of Core is in the result, unchanged; an addition is dropped
     * when it overlaps a marked Core match at least as long, and otherwise covers the Core matches it overlaps
     * ([TermMark.covered]: "neural network" is one term, not "network"). So marked terms never overlap.
     */
    fun marks(text: String, language: Lang): List<TermMark> {
        val fromCore = core.marks(text, language)
        val candidates = ArrayList<TermMark>()
        var offset = 0
        for (line in text.split('\n')) {
            val loans = if (language == Lang.VI) loanwords?.lookup(line, Lang.EN).orEmpty() else emptyList()
            for (m in loans + notes?.lookup(line, language).orEmpty()) candidates += TermMark(offset + m.start, offset + m.end, m.entry, doubt = null)
            offset += line.length + 1
        }
        // Longest first; Core's loanword before the app's note on the same span (the sort is stable).
        val added = ArrayList<TermMark>()
        for (c in candidates.sortedByDescending { it.length }) {
            if (added.any { it.overlaps(c) }) continue
            if (fromCore.any { it.marked && it.overlaps(c) && it.length >= c.length }) continue
            added += c
        }
        return (fromCore.map { m -> if (added.any { it.overlaps(m) }) m.copy(covered = true) else m } + added)
            .sortedBy { it.start }
            .map { m -> if (m.marked) m.copy(detail = notes?.detailOf(m.entry.term).orEmpty()) else m }
    }

    private val TermMark.length: Int get() = end - start

    private fun TermMark.overlaps(other: TermMark): Boolean = start < other.end && other.start < end
}
