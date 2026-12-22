package vn.viettechtrans.app.mt.glossary

import java.text.Normalizer
import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import vn.viettechtrans.app.mt.Lang

/** One entry of the Core glossary bundle (`entries[]` of `lookup/package.json`). */
@Serializable
data class GlossaryEntry(
    /** "en" or "vi": the language of [term]. */
    val language: String,
    val term: String,
    /** [term] in the other language. */
    val translation: String,
    @SerialName("definition_en") val definitionEn: String = "",
    @SerialName("definition_vi") val definitionVi: String = "",
    /** Where Core took the entry from; not a context label of the text. */
    val groups: List<String> = emptyList(),
)

/** A glossary term found in a text: `text.substring(start, end)` (UTF-16 offsets) is the span Core reports. */
data class GlossaryMatch(val start: Int, val end: Int, val entry: GlossaryEntry)

/**
 * Core 9 glossary (docs/contracts/mt_package_v3.md §7): the locked bundle `phase03-glossary-bundle` and a port
 * of Core's matcher `core9.phase03.lookup.lookup`. It only finds terms in a translation B for display: B is never
 * changed and the glossary never reaches the translation input.
 *
 * Matching equals Core's (GlossaryParityTest runs Core's own function over about 27 600 texts): B and the terms
 * are folded by combining cluster (NFC, then Python `casefold`), each whitespace run becomes one space; a term
 * matches where its folded form occurs and the folded characters before and after it are neither alphanumeric
 * nor `_ + #`; the longest matches win (length in code points of B, then position, then term), overlaps are
 * dropped, and the result is in reading order. The Python predicates are in [PyUnicode] (with the one known
 * difference: characters newer than the runtime's Unicode version). Offsets are UTF-16 indices into B, where
 * Core reports Python code point indices; both give the same substring.
 */
class Glossary internal constructor(
    /** Bundle `version` (50 for the Core 9 handoff). */
    val version: Int,
    /** Revision of the glossary package ("r02"), from the bundle's package references; null when absent. */
    val revision: String?,
    /**
     * false: not every batch of Core's manifest is in the bundle yet; the UI calls the list temporary. true would not
     * mean the meanings are reviewed (Core phase02 GLOSSARY.md: `complete` only says every batch was imported).
     */
    val complete: Boolean,
    val entries: List<GlossaryEntry>,
) {
    /** Terms of each language, folded once, by their first folded code point. */
    private val index: Map<String, Map<Int, Array<Term>>> = entries
        .map { Term(it, foldTerm(it.term)) }
        .groupBy { it.entry.language }
        .mapValues { (_, terms) -> terms.groupBy { it.cps[0] }.mapValues { it.value.toTypedArray() } }

    /** "v50/r02" (or "v50" without a revision), shown with the terms. */
    val label: String get() = "v$version" + (revision?.let { "/$it" } ?: "")

    /** Glossary terms of [language] in [text] (Core `lookup(text, language, entries)["matches"]`), in reading order. */
    fun lookup(text: String, language: Lang): List<GlossaryMatch> {
        val terms = index[language.code] ?: return emptyList()
        val b = fold(text)
        val found = ArrayList<Candidate>()
        for (pos in 0 until b.size) {
            // Core drops an occurrence whose left neighbour is a word character; checking it first skips the
            // positions inside words without changing the result.
            if (pos > 0 && isWordOrSymbol(b.cps[pos - 1])) continue
            val starting = terms[b.cps[pos]] ?: continue
            for (term in starting) {
                val end = pos + term.cps.size
                if (end > b.size || !occursAt(b.cps, pos, term.cps)) continue
                if (end < b.size && isWordOrSymbol(b.cps[end])) continue
                val start16 = b.starts[pos]
                val end16 = b.ends[end - 1]
                found += Candidate(start16, end16, text.codePointCount(start16, end16), term.entry)
            }
        }
        found.sortWith(LONGEST_FIRST)
        val kept = ArrayList<Candidate>()
        for (m in found) {
            if (kept.none { m.start < it.end && it.start < m.end }) kept += m
        }
        kept.sortBy { it.start }
        return kept.map { GlossaryMatch(it.start, it.end, it.entry) }
    }

    private class Term(val entry: GlossaryEntry, val cps: IntArray)

    /** [length] counts code points like Core's sort key (`end - start` on a Python str). */
    private class Candidate(val start: Int, val end: Int, val length: Int, val entry: GlossaryEntry)

    companion object {
        /** In the MT package (mt_package_v3.md §2), copied byte for byte from Core's `lookup/package.json`. */
        const val ASSET = "mt/glossary.json"
        const val SCHEMA_VERSION = 1
        const val KIND = "phase03-glossary-bundle"

        private val json = Json { ignoreUnknownKeys = true }
        private val REVISION = Regex("(?:^|/)(r\\d+)(?:/|$)")

        /**
         * Parses and checks a bundle (schema 1, kind [KIND], entries in "en"/"vi" with a non-blank term).
         * Throws [IllegalArgumentException] (also for malformed JSON) when it is not one.
         */
        fun parse(text: String): Glossary {
            val bundle = json.decodeFromString(Bundle.serializer(), text)
            require(bundle.schemaVersion == SCHEMA_VERSION) { "glossary schema_version ${bundle.schemaVersion}" }
            require(bundle.kind == KIND) { "glossary kind ${bundle.kind}" }
            val revision = listOfNotNull(bundle.revisionBinding?.updateRef, bundle.packageRef, bundle.revisionBinding?.packageRef)
                .firstNotNullOfOrNull { ref -> REVISION.find(ref)?.groupValues?.get(1) }
            return of(bundle.entries, bundle.version, revision, bundle.complete)
        }

        /** A glossary of [entries] (bundles and tests). */
        internal fun of(entries: List<GlossaryEntry>, version: Int = 0, revision: String? = null, complete: Boolean = false): Glossary {
            require(entries.isNotEmpty()) { "glossary has no entries" }
            for (e in entries) {
                require(e.language == "en" || e.language == "vi") { "glossary entry language ${e.language}" }
            }
            return Glossary(version, revision, complete, entries)
        }

        /** Core `need(term.strip(), 'Term rỗng')`, checked once at load instead of on every lookup. */
        private fun foldTerm(term: String): IntArray {
            val folded = fold(term)
            val cps = folded.cps.copyOf(folded.size)
            require(cps.any { !PyUnicode.isSpace(it) }) { "glossary term is blank: \"$term\"" }
            return cps
        }

        /** Core's boundary: `c.isalnum() or c == '_' or c in '+#'`. */
        private fun isWordOrSymbol(cp: Int): Boolean = cp == '_'.code || cp == '+'.code || cp == '#'.code || PyUnicode.isAlnum(cp)

        private fun occursAt(text: IntArray, pos: Int, term: IntArray): Boolean {
            for (k in term.indices) {
                if (text[pos + k] != term[k]) return false
            }
            return true
        }

        /** Core's `sorted(key=(-(end - start), start, term))`; Python compares strings by code point. */
        private val LONGEST_FIRST = Comparator<Candidate> { a, b ->
            when {
                a.length != b.length -> b.length.compareTo(a.length)
                a.start != b.start -> a.start.compareTo(b.start)
                else -> compareCodePoints(a.entry.term, b.entry.term)
            }
        }

        private fun compareCodePoints(a: String, b: String): Int {
            var i = 0
            var j = 0
            while (i < a.length && j < b.length) {
                val x = a.codePointAt(i)
                val y = b.codePointAt(j)
                if (x != y) return x.compareTo(y)
                i += Character.charCount(x)
                j += Character.charCount(y)
            }
            return (a.length - i).compareTo(b.length - j)
        }
    }

    @Serializable
    private class Bundle(
        @SerialName("schema_version") val schemaVersion: Int,
        val kind: String,
        val version: Int,
        val complete: Boolean,
        val entries: List<GlossaryEntry>,
        @SerialName("package_ref") val packageRef: String? = null,
        @SerialName("revision_binding") val revisionBinding: RevisionBinding? = null,
    )

    @Serializable
    private class RevisionBinding(
        @SerialName("update_ref") val updateRef: String? = null,
        @SerialName("package_ref") val packageRef: String? = null,
    )
}

/** An entry found in a translation but not marked in it ([TermDisplay]), with the reason shown in the terms card. */
data class DoubtfulTerm(val entry: GlossaryEntry, val doubt: Doubt)

/** The glossary entries to show for one translation: each entry once, in reading order. */
data class TermsFound(
    /** Entries marked in the translation (DR-12), at most the limit given. */
    val entries: List<GlossaryEntry>,
    /** Further distinct marked entries that were found but are not in [entries]. */
    val more: Int,
    /** [Glossary.label] of the glossary they come from ("v50/r02"). */
    val glossaryLabel: String,
    /** [Glossary.complete]: false for a temporary list. */
    val complete: Boolean,
    /** Entries found but not marked ([TermDisplay.doubtOf]), all of them, in reading order. */
    val doubtful: List<DoubtfulTerm> = emptyList(),
)

/** At most [max] entries of [language] found in [text] (a term repeated in the text is listed once); null when none. */
fun Glossary.termsFound(text: String, language: Lang, max: Int): TermsFound? = termsFound(listOf(text), language, max)

/**
 * [termsFound] over several model outputs, each looked up on its own (no term spans two of them), entries in the
 * order of [texts] and listed once.
 */
fun Glossary.termsFound(texts: List<String>, language: Lang, max: Int): TermsFound? =
    termsOf(texts.flatMap { lookup(it, language) }.map { it.entry }.distinct(), max)

/** [found] (distinct, reading order) split into marked entries (at most [max]) and doubtful ones; null when empty. */
internal fun Glossary.termsOf(found: List<GlossaryEntry>, max: Int): TermsFound? {
    if (found.isEmpty()) return null
    val sure = found.filter { TermDisplay.doubtOf(it) == null }
    val doubtful = found.mapNotNull { e -> TermDisplay.doubtOf(e)?.let { DoubtfulTerm(e, it) } }
    return TermsFound(sure.take(max), sure.size - minOf(sure.size, max), label, complete, doubtful)
}

/**
 * Core `folded_spans`: [cps] are the folded code points of a text, and folded code point i came from the UTF-16
 * range `[starts[i], ends[i])` of the text (its whole cluster; a merged space covers the whole whitespace run).
 */
internal class Folded(val cps: IntArray, val starts: IntArray, val ends: IntArray, val size: Int)

/**
 * Core `folded_spans(text)`: each cluster (a code point and the combining marks after it) is NFC-normalized and
 * case-folded; a cluster that folds to whitespace becomes one space, merged into the previous folded space.
 */
internal fun fold(text: String): Folded {
    val n = text.length
    var cps = IntArray(n + 4)
    var starts = IntArray(n + 4)
    var ends = IntArray(n + 4)
    var size = 0
    val value = IntList()
    var i = 0
    while (i < n) {
        val first = text.codePointAt(i)
        var end = i + Character.charCount(first)
        while (end < n) {
            val cp = text.codePointAt(end)
            if (!PyUnicode.isCombining(cp)) break
            end += Character.charCount(cp)
        }
        value.clear()
        if (first < 0x80 && end == i + 1) {
            PyUnicode.caseFold(first, value) // a lone ASCII character is its own NFC
        } else {
            val nfc = Normalizer.normalize(text.substring(i, end), Normalizer.Form.NFC)
            var k = 0
            while (k < nfc.length) {
                val cp = nfc.codePointAt(k)
                PyUnicode.caseFold(cp, value)
                k += Character.charCount(cp)
            }
        }
        var space = value.size > 0
        for (k in 0 until value.size) space = space && PyUnicode.isSpace(value[k])
        if (space) {
            if (size > 0 && cps[size - 1] == ' '.code) {
                ends[size - 1] = end
                i = end
                continue
            }
            value.clear()
            value.add(' '.code)
        }
        if (size + value.size > cps.size) {
            val capacity = maxOf(cps.size * 2, size + value.size)
            cps = cps.copyOf(capacity)
            starts = starts.copyOf(capacity)
            ends = ends.copyOf(capacity)
        }
        for (k in 0 until value.size) {
            cps[size] = value[k]
            starts[size] = i
            ends[size] = end
            size++
        }
        i = end
    }
    return Folded(cps, starts, ends, size)
}
