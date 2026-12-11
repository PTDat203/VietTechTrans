package vn.viettechtrans.app.mt.t5

import java.nio.ByteBuffer
import java.nio.ByteOrder

/**
 * Pure-Kotlin port of the Core 9th A10/10 tokenizer: Hugging Face `T5TokenizerFast` as transformers 4.57.6 /
 * tokenizers 0.22 run the candidate's tokenizer.json (contract mt_package_v3 §5). [encode] takes the whole model
 * input (`"en: "`/`"vi: "` + text) and returns its ids with the trailing `</s>`:
 *  1. special tokens are cut out of the raw text first (leftmost, longest), never normalized;
 *  2. every other piece is normalized: Precompiled charsmap (nmt_nfkc) per extended grapheme cluster, then every run
 *     of 2+ spaces becomes one space;
 *  3. Metaspace: ' ' -> '▁', '▁' prepended to a piece that does not start with one, a new word at every '▁';
 *  4. BPE per word (lowest merge rank first), characters outside the vocabulary -> `<unk>`, adjacent `<unk>` fused;
 *  5. `</s>` appended.
 * [decode] is `decode(ids, skip_special_tokens=True)`: special ids (incl. `<unk>`) dropped, '▁' -> ' ' except in the
 * first remaining token where it is dropped (Metaspace decoder), no cleanup (clean_up_tokenization_spaces=false).
 *
 * The files come from tools/mt/t5_tokenizer_fixtures.py `export_tokenizer_files` (which refuses any other pipeline);
 * T5TokenizerParityTest checks every fixture row against Hugging Face. Thread-safe.
 */
class T5Tokenizer private constructor(
    private val tokens: Array<String>,
    private val charIds: LongIntMap,
    private val mergeRanks: LongIntMap,
    private val mergeIds: IntArray,
    private val charsmap: Precompiled,
    specialTokens: List<SpecialToken>,
    /** Also the decoder start id of this model. */
    val padId: Int,
    val eosId: Int,
    val unkId: Int,
    private val fuseUnk: Boolean,
) {
    /** An added special token (`<pad>`, `</s>`, `<unk>`, `<extra_id_N>`): matched verbatim, skipped by [decode]. */
    data class SpecialToken(val id: Int, val content: String)

    val vocabSize: Int get() = tokens.size

    // Longest first, so the first one found at a position is the leftmost-longest match (tokenizers' Aho-Corasick).
    private val specials = specialTokens.sortedByDescending { it.content.length }
    private val specialFirstChars = specials.map { it.content[0] }.distinct().joinToString("")
    private val skipOnDecode = BooleanArray(tokens.size).also { skip -> specialTokens.forEach { skip[it.id] = true } }

    // Word -> ids, like the BPE cache of tokenizers (results do not depend on it).
    private val cache = object : LinkedHashMap<String, IntArray>(256, 0.75f, false) {
        override fun removeEldestEntry(eldest: MutableMap.MutableEntry<String, IntArray>?): Boolean = size > CACHE_WORDS
    }

    /** Ids of [text] (the caller includes the direction prefix), ending with `</s>`. */
    fun encode(text: String): IntArray {
        val out = IntBuilder(text.length / 2 + 8)
        splitSpecials(text, { encodePiece(it, out) }, { out.add(it.id) })
        out.add(eosId)
        return out.toArray()
    }

    /**
     * The characters of [text] that [encode] turns into `<unk>`, as typed (whole extended grapheme clusters, distinct, in
     * order of appearance). The model never sees them and its vocabulary cannot write them, so no translation keeps them:
     * the Core 9 vocabulary has ASCII, the Vietnamese letters and – ’ “ ” only, so ₫ € × ≥ → ° µ ü — and emoji are lost.
     * [Unreadable.all] names every such cluster (R12: none of them can come back inside a literal). [Unreadable.content]
     * leaves out a cluster whose only lost part is a [drawingOnly] mark, since in "2️⃣" or "Việt‍Nam" the model still
     * reads the 2 and the t (R08 looks at these). [Unreadable.rewritten] names the other clusters the vocabulary cannot
     * write as typed: the normalizer turns them into characters it can read ("…" into "...", "²" into "2", "™" into
     * "TM", a zero-width or no-break space and "▁" into a space), so a literal holding one cannot come back either (R12).
     * The meaning mostly stays; not for a superscript after a digit ("2³²" is read as "232", R08: TextRules.rewrittenNumbers).
     * Special tokens are cut out first and not counted, as in [encode].
     */
    fun unreadable(text: String): Unreadable {
        val all = LinkedHashSet<String>()
        val content = LinkedHashSet<String>()
        val rewritten = LinkedHashSet<String>()
        splitSpecials(text, { piece ->
            charsmap.clusters(piece) { cluster, normalized ->
                var lost = false
                var k = 0
                while (k < normalized.length) {
                    val cp = normalized.codePointAt(k)
                    if (cp != ' '.code && charIds.get(cp.toLong()) < 0) {
                        lost = true
                        if (!drawingOnly(cp)) {
                            content += cluster
                            break
                        }
                    }
                    k += Character.charCount(cp)
                }
                if (lost) all += cluster else if (!writable(cluster)) rewritten += cluster
            }
        }, {})
        return Unreadable(all.toList(), content.toList(), rewritten.toList())
    }

    /**
     * Whether every character of [cluster] is one the vocabulary can write (a space counts). "▁" does not: it is the
     * vocabulary's word mark, which encoding reads as a space and decoding never writes.
     */
    private fun writable(cluster: String): Boolean {
        var k = 0
        while (k < cluster.length) {
            val cp = cluster.codePointAt(k)
            if (cp == SPACE.code || cp != ' '.code && charIds.get(cp.toLong()) < 0) return false
            k += Character.charCount(cp)
        }
        return true
    }

    /**
     * Result of [unreadable], each as typed and in order: [content] is the part of [all] that loses more than drawing
     * marks; [rewritten] are the clusters read as something else, which no output can write as typed either.
     */
    data class Unreadable(val all: List<String>, val content: List<String>, val rewritten: List<String> = emptyList())

    /** tokenizers' added-token split: [special] for every special token (leftmost, longest), [piece] for the text between. */
    private inline fun splitSpecials(text: String, piece: (String) -> Unit, special: (SpecialToken) -> Unit) {
        var pieceStart = 0
        var i = 0
        while (i < text.length) {
            val s = if (specialFirstChars.indexOf(text[i]) >= 0) specials.firstOrNull { text.startsWith(it.content, i) } else null
            if (s == null) {
                i++
                continue
            }
            if (i > pieceStart) piece(text.substring(pieceStart, i))
            special(s)
            i += s.content.length
            pieceStart = i
        }
        if (pieceStart < text.length) piece(text.substring(pieceStart))
    }

    /** Text of generated [ids] as Core decodes it (skip_special_tokens=True); unknown ids are dropped like tokenizers does. */
    fun decode(ids: IntArray): String {
        val sb = StringBuilder(ids.size * 4)
        var first = true
        for (id in ids) {
            if (id < 0 || id >= tokens.size || skipOnDecode[id]) continue
            for (ch in tokens[id]) {
                if (ch != SPACE) sb.append(ch) else if (!first) sb.append(' ')
            }
            first = false
        }
        return sb.toString()
    }

    /** The normalizer Sequence: Precompiled, then Replace(' {2,}' -> ' '). */
    private fun normalize(piece: String): String {
        val s = charsmap.normalize(piece)
        if (!s.contains("  ")) return s
        val out = StringBuilder(s.length)
        var i = 0
        while (i < s.length) {
            val ch = s[i++]
            out.append(ch)
            if (ch == ' ') while (i < s.length && s[i] == ' ') i++
        }
        return out.toString()
    }

    /** Normalizer, Metaspace and BPE for the text between special tokens (tokenizers runs them per piece). */
    private fun encodePiece(piece: String, out: IntBuilder) {
        val normalized = normalize(piece)
        if (normalized.isEmpty()) return
        val meta = StringBuilder(normalized.length + 1)
        if (normalized[0] != ' ' && normalized[0] != SPACE) meta.append(SPACE)
        for (ch in normalized) meta.append(if (ch == ' ') SPACE else ch)
        var wordStart = 0
        for (j in 1 until meta.length) {
            if (meta[j] == SPACE) {
                word(meta.substring(wordStart, j), out)
                wordStart = j
            }
        }
        word(meta.substring(wordStart), out)
    }

    private fun word(w: String, out: IntBuilder) {
        val cached = synchronized(cache) { cache[w] }
        val ids = cached ?: bpe(w).also { if (w.length <= CACHE_MAX_CHARS) synchronized(cache) { cache[w] = it } }
        out.addAll(ids)
    }

    /**
     * tokenizers 0.22 `BPE::merge_word` + `Word::merge_all` without dropout: one symbol per code point, then merges by
     * (rank, position) from a priority queue. The merge list is not in "parts before results" order (18k merges use a
     * token made by a later rank), so only this exact algorithm, including how it skips stale entries, gives the same ids.
     */
    private fun bpe(w: String): IntArray {
        val sym = IntArray(w.length)
        var n = 0
        var lastUnk = false
        var i = 0
        while (i < w.length) {
            val cp = w.codePointAt(i)
            i += Character.charCount(cp)
            val id = charIds.get(cp.toLong())
            if (id >= 0) {
                sym[n++] = id
                lastUnk = false
            } else if (!(fuseUnk && lastUnk)) {
                sym[n++] = unkId
                lastUnk = true
            }
        }
        if (n < 2) return sym.copyOf(n)
        val prev = IntArray(n) { it - 1 }
        val next = IntArray(n) { if (it == n - 1) -1 else it + 1 }
        val removed = BooleanArray(n)
        val queue = MergeQueue(n)
        for (k in 0 until n - 1) {
            val rank = rank(sym[k], sym[k + 1])
            if (rank >= 0) queue.push(rank, k)
        }
        var left = n
        while (queue.size > 0) {
            val top = queue.pop()
            val pos = top.toInt()
            if (removed[pos]) continue
            val right = next[pos]
            if (right == -1) continue
            // tokenizers re-checks only that the pair still merges into the same token (not the same rank).
            val newId = mergeIds[(top ushr 32).toInt()]
            val current = rank(sym[pos], sym[right])
            if (current < 0 || mergeIds[current] != newId) continue
            sym[pos] = newId
            val after = next[right]
            next[pos] = after
            removed[right] = true
            left--
            if (after != -1) prev[after] = pos
            val before = prev[pos]
            if (before >= 0) {
                val r = rank(sym[before], newId)
                if (r >= 0) queue.push(r, before)
            }
            if (after != -1) {
                val r = rank(newId, sym[after])
                if (r >= 0) queue.push(r, pos)
            }
        }
        val ids = IntArray(left)
        var k = 0
        for (j in 0 until n) if (!removed[j]) ids[k++] = sym[j]
        return ids
    }

    private fun rank(a: Int, b: Int): Int = mergeRanks.get(pairKey(a, b))

    companion object {
        private const val SPACE = '\u2581' // '▁', Metaspace replacement
        private const val CACHE_WORDS = 10_000
        private const val CACHE_MAX_CHARS = 64

        private fun pairKey(a: Int, b: Int): Long = (a.toLong() shl 32) or (b.toLong() and 0xFFFFFFFFL)

        /**
         * Marks that only change how the character before them is drawn or joined: variation selectors (emoji or text
         * style), the enclosing frames of symbols (the keycap of 2️⃣, circle, square, diamond, screen, triangle), ZWNJ/ZWJ,
         * the grapheme joiner, emoji skin tones and emoji tags. Losing one loses nothing the model could translate (see
         * [unreadable]). The prohibition slash U+20E0 ("P⃠") and the Cyrillic number signs carry meaning, so they are not here.
         */
        internal fun drawingOnly(cp: Int): Boolean =
            cp in 0xFE00..0xFE0F || cp in 0xE0100..0xE01EF || cp == 0x200C || cp == 0x200D || cp == 0x034F ||
                cp in 0x1F3FB..0x1F3FF || cp in 0xE0020..0xE007F || cp in 0x20DD..0x20DF || cp in 0x20E2..0x20E4

        /**
         * Builds the tokenizer from the exported files (vocab.txt: line i = token i; merges.txt: "a b" per line in rank
         * order; charsmap.bin) and the manifest's special tokens and ids.
         */
        fun load(
            vocab: ByteArray,
            merges: ByteArray,
            charsmap: ByteArray,
            specialTokens: List<SpecialToken>,
            padId: Int,
            eosId: Int,
            unkId: Int,
            fuseUnk: Boolean,
        ): T5Tokenizer {
            val tokens = lines(vocab, "vocab.txt").toTypedArray()
            require(tokens.isNotEmpty()) { "vocab.txt rỗng" }
            val ids = HashMap<String, Int>(tokens.size * 2)
            tokens.forEachIndexed { i, t -> require(ids.put(t, i) == null) { "vocab.txt có token lặp: $t" } }
            for (id in intArrayOf(padId, eosId, unkId)) require(id in tokens.indices) { "Id đặc biệt $id nằm ngoài vocab.txt" }
            for (s in specialTokens) {
                require(s.content.isNotEmpty() && s.id in tokens.indices && tokens[s.id] == s.content) {
                    "Token đặc biệt ${s.content} (id ${s.id}) không khớp vocab.txt"
                }
            }
            // BPE looks up single characters only; multi-character tokens appear through merges.
            val charIds = LongIntMap(1024)
            tokens.forEachIndexed { i, t ->
                if (t.isNotEmpty() && Character.charCount(t.codePointAt(0)) == t.length) charIds.put(t.codePointAt(0).toLong(), i)
            }
            val mergeLines = lines(merges, "merges.txt")
            val ranks = LongIntMap(mergeLines.size)
            val newIds = IntArray(mergeLines.size)
            mergeLines.forEachIndexed { rank, line ->
                val space = line.indexOf(' ')
                require(space > 0 && space < line.length - 1 && line.indexOf(' ', space + 1) < 0) { "merges.txt dòng ${rank + 1} sai dạng" }
                val a = ids[line.substring(0, space)]
                val b = ids[line.substring(space + 1)]
                val merged = ids[line.substring(0, space) + line.substring(space + 1)]
                require(a != null && b != null && merged != null) { "merges.txt dòng ${rank + 1} dùng token ngoài vocab.txt" }
                ranks.put(pairKey(a, b), rank) // a repeated pair keeps its last rank, as tokenizers' HashMap does
                newIds[rank] = merged
            }
            return T5Tokenizer(tokens, charIds, ranks, newIds, Precompiled(charsmap), specialTokens, padId, eosId, unkId, fuseUnk)
        }

        /** One entry per '\n'-terminated line; entries never contain line breaks (export_tokenizer_files checks). */
        private fun lines(bytes: ByteArray, name: String): List<String> {
            val text = String(bytes, Charsets.UTF_8)
            if (text.isEmpty()) return emptyList()
            require(text.endsWith('\n') && text.indexOf('\r') < 0) { "$name sai định dạng dòng" }
            return text.substring(0, text.length - 1).split('\n')
        }
    }

    /**
     * tokenizers' `Precompiled` normalizer (spm_precompiled): SentencePiece's charsmap (Darts double-array trie + NUL-
     * terminated replacements) applied per extended grapheme cluster. A cluster under 6 UTF-8 bytes is replaced by the
     * replacement of its *shortest* matching prefix, dropping the rest of the cluster ("e" U+0302 U+0301 -> "ê"); otherwise
     * every code point is looked up alone. SentencePiece's own normalizer takes the longest match instead, so
     * marian.SentencePiece.Normalizer gives different text here.
     */
    private class Precompiled(charsmap: ByteArray) {
        private val trie: IntArray
        private val replacements: ByteArray

        init {
            require(charsmap.size >= 4) { "charsmap.bin rỗng" }
            val buf = ByteBuffer.wrap(charsmap).order(ByteOrder.LITTLE_ENDIAN)
            val trieBytes = buf.getInt(0)
            require(trieBytes >= 0 && trieBytes % 4 == 0 && 4L + trieBytes <= charsmap.size) { "charsmap.bin hỏng" }
            trie = IntArray(trieBytes / 4) { buf.getInt(4 + it * 4) }
            replacements = charsmap.copyOfRange(4 + trieBytes, charsmap.size)
        }

        fun normalize(text: String): String {
            val sb = StringBuilder(text.length + 8)
            forEachCluster(text) { cps, start, end, whole -> appendCluster(sb, cps, start, end, whole) }
            return sb.toString()
        }

        /** Every extended grapheme cluster of [text] as typed, with the text [normalize] makes of it. */
        fun clusters(text: String, each: (cluster: String, normalized: String) -> Unit) {
            val sb = StringBuilder()
            forEachCluster(text) { cps, start, end, whole ->
                sb.setLength(0)
                appendCluster(sb, cps, start, end, whole)
                each(String(cps, start, end - start), sb.toString())
            }
        }

        /** Calls [each] per cluster cps[start, end) with the replacement of the whole cluster (null: look up each code point). */
        private inline fun forEachCluster(text: String, each: (cps: IntArray, start: Int, end: Int, whole: String?) -> Unit) {
            val cps = codePoints(text)
            val n = cps.size
            val classes = IntArray(n) { GraphemeBreak.classOf(cps[it]) }
            var start = 0
            while (start < n) {
                var end = start + 1
                var bytes = utf8Length(cps[start])
                while (end < n && !GraphemeBreak.isBoundary(classes, end)) bytes += utf8Length(cps[end++])
                each(cps, start, end, if (bytes < 6) shortestMatch(cps, start, end) else null)
                start = end
            }
        }

        private fun appendCluster(sb: StringBuilder, cps: IntArray, start: Int, end: Int, whole: String?) {
            if (whole != null) {
                sb.append(whole)
                return
            }
            for (k in start until end) {
                val r = shortestMatch(cps, k, k + 1)
                if (r != null) sb.append(r) else sb.appendCodePoint(cps[k])
            }
        }

        /** Replacement of the first (shortest) key that is a prefix of the UTF-8 of cps[from, to), as common_prefix_search()[0]. */
        private fun shortestMatch(cps: IntArray, from: Int, to: Int): String? {
            if (trie.isEmpty()) return null
            var node = offset(trie[0])
            for (k in from until to) {
                val cp = cps[k]
                val len = utf8Length(cp)
                for (j in 0 until len) {
                    val b = utf8Byte(cp, len, j)
                    if (b == 0) return null
                    node = node xor b
                    if (node < 0 || node >= trie.size) return null
                    val unit = trie[node]
                    if (label(unit) != b) return null
                    node = node xor offset(unit)
                    if (hasLeaf(unit)) return if (node in trie.indices) replacement(trie[node] and 0x7FFFFFFF) else null
                }
            }
            return null
        }

        private fun replacement(at: Int): String {
            var end = at
            while (end < replacements.size && replacements[end] != 0.toByte()) end++
            return String(replacements, at, end - at, Charsets.UTF_8)
        }

        private fun hasLeaf(unit: Int) = (unit ushr 8) and 1 == 1
        private fun label(unit: Int) = unit and (0x80000000.toInt() or 0xFF)
        private fun offset(unit: Int) = (unit ushr 10) shl ((unit and (1 shl 9)) ushr 6)

        private companion object {
            /** Code points of [text]; an unpaired surrogate (not valid UTF-8, so never in Core's input) becomes U+FFFD. */
            fun codePoints(text: String): IntArray {
                val out = IntArray(text.length)
                var n = 0
                var i = 0
                while (i < text.length) {
                    val ch = text[i]
                    if (Character.isHighSurrogate(ch) && i + 1 < text.length && Character.isLowSurrogate(text[i + 1])) {
                        out[n++] = Character.toCodePoint(ch, text[i + 1])
                        i += 2
                    } else {
                        out[n++] = if (Character.isSurrogate(ch)) 0xFFFD else ch.code
                        i++
                    }
                }
                return out.copyOf(n)
            }

            fun utf8Length(cp: Int) = when {
                cp < 0x80 -> 1
                cp < 0x800 -> 2
                cp < 0x10000 -> 3
                else -> 4
            }

            fun utf8Byte(cp: Int, len: Int, j: Int): Int = when (len) {
                1 -> cp
                2 -> if (j == 0) 0xC0 or (cp shr 6) else 0x80 or (cp and 0x3F)
                3 -> when (j) {
                    0 -> 0xE0 or (cp shr 12)
                    1 -> 0x80 or ((cp shr 6) and 0x3F)
                    else -> 0x80 or (cp and 0x3F)
                }
                else -> when (j) {
                    0 -> 0xF0 or (cp shr 18)
                    1 -> 0x80 or ((cp shr 12) and 0x3F)
                    2 -> 0x80 or ((cp shr 6) and 0x3F)
                    else -> 0x80 or (cp and 0x3F)
                }
            }
        }
    }

    /**
     * Extended grapheme cluster boundaries (UAX #29, rules GB3-GB13 incl. GB9c Indic conjuncts and GB11 emoji ZWJ
     * sequences) with the Unicode 16.0 data that unicode-segmentation 1.12 compiles into tokenizers 0.22. They matter
     * because Precompiled maps a short cluster as a whole. TABLE is generated by
     * `python -I tools/mt/t5_tokenizer_fixtures.py --kotlin-grapheme-table`: "<hex start><class letter>" per run of code
     * points, the probe rows of the parity fixtures check it against tokenizers.
     */
    private object GraphemeBreak {
        private const val OTHER = 0
        private const val CONTROL = 1
        private const val CR = 2
        private const val LF = 3
        private const val EXTEND = 4 // Indic_Conjunct_Break=None (ZWNJ)
        private const val EXTEND_INCB = 5 // Indic_Conjunct_Break=Extend
        private const val LINKER = 6 // Extend, Indic_Conjunct_Break=Linker
        private const val ZWJ = 7
        private const val REGIONAL = 8
        private const val PREPEND = 9
        private const val SPACING_MARK = 10
        private const val L = 11
        private const val V = 12
        private const val T = 13
        private const val LV = 14
        private const val LVT = 15
        private const val PICTOGRAPHIC = 16 // Other + Extended_Pictographic
        private const val CONSONANT = 17 // Other + Indic_Conjunct_Break=Consonant
        private const val HANGUL = 18 // table only: LV or LVT by the syllable arithmetic

        private const val TABLE =
            "0CaNbCdReC20O7fCa0Oa9GaaOadCaeGafO300X370O483X48aO591X5beO5bfX5c0O5c1X5c3O5c4X5c6O5c7X5c8O600P606O61" +
                "0X61bO61cC61dO64bX660O670X671O6d6X6ddP6deO6dfX6e5O6e7X6e9O6eaX6eeO70fP710O711X712O730X74bO7a6X7b1O7e" +
                "bX7f4O7fdX7feO816X81aO81bX824O825X828O829X82eO859X85cO890P892O897X8a0O8caX8e2P8e3X903S904O915Q93aX93" +
                "bS93cX93dO93eS941X949S94dK94eS950O951X958Q960O962X964O978Q980O981X982S984O995Q9a9O9aaQ9b1O9b2Q9b3O9b" +
                "6Q9baO9bcX9bdO9beX9bfS9c1X9c5O9c7S9c9O9cbS9cdK9ceO9d7X9d8O9dcQ9deO9dfQ9e0O9e2X9e4O9f0Q9f2O9feX9ffOa0" +
                "1Xa03Sa04Oa3cXa3dOa3eSa41Xa43Oa47Xa49Oa4bXa4eOa51Xa52Oa70Xa72Oa75Xa76Oa81Xa83Sa84Oa95Qaa9OaaaQab1Oab" +
                "2Qab4Oab5QabaOabcXabdOabeSac1Xac6Oac7Xac9SacaOacbSacdKaceOae2Xae4Oaf9QafaXb00Ob01Xb02Sb04Ob15Qb29Ob2" +
                "aQb31Ob32Qb34Ob35Qb3aOb3cXb3dOb3eXb40Sb41Xb45Ob47Sb49Ob4bSb4dKb4eOb55Xb58Ob5cQb5eOb5fQb60Ob62Xb64Ob7" +
                "1Qb72Ob82Xb83ObbeXbbfSbc0Xbc1Sbc3Obc6Sbc9ObcaSbcdXbceObd7Xbd8Oc00Xc01Sc04Xc05Oc15Qc29Oc2aQc3aOc3cXc3" +
                "dOc3eXc41Sc45Oc46Xc49Oc4aXc4dKc4eOc55Xc57Oc58Qc5bOc62Xc64Oc81Xc82Sc84OcbcXcbdOcbeScbfXcc1Scc2Xcc3Scc" +
                "5Occ6Xcc9OccaXcceOcd5Xcd7Oce2Xce4Ocf3Scf4Od00Xd02Sd04Od15Qd3bXd3dOd3eXd3fSd41Xd45Od46Sd49Od4aSd4dKd4" +
                "ePd4fOd57Xd58Od62Xd64Od81Xd82Sd84OdcaXdcbOdcfXdd0Sdd2Xdd5Odd6Xdd7Odd8SddfXde0Odf2Sdf4Oe31Xe32Oe33Se3" +
                "4Xe3bOe47Xe4fOeb1Xeb2Oeb3Seb4XebdOec8XecfOf18Xf1aOf35Xf36Of37Xf38Of39Xf3aOf3eSf40Of71Xf7fSf80Xf85Of8" +
                "6Xf88Of8dXf98Of99XfbdOfc6Xfc7O102dX1031S1032X1038O1039X103bS103dX103fO1056S1058X105aO105eX1061O1071X" +
                "1075O1082X1083O1084S1085X1087O108dX108eO109dX109eO1100L1160V11a8T1200O135dX1360O1712X1716O1732X1735O" +
                "1752X1754O1772X1774O17b4X17b6S17b7X17beS17c6X17c7S17c9X17d4O17ddX17deO180bX180eC180fX1810O1885X1887O" +
                "18a9X18aaO1920X1923S1927X1929S192cO1930S1932X1933S1939X193cO1a17X1a19S1a1bX1a1cO1a55S1a56X1a57S1a58X" +
                "1a5fO1a60X1a61O1a62X1a63O1a65X1a6dS1a73X1a7dO1a7fX1a80O1ab0X1acfO1b00X1b04S1b05O1b34X1b3eS1b42X1b45O" +
                "1b6bX1b74O1b80X1b82S1b83O1ba1S1ba2X1ba6S1ba8X1baeO1be6X1be7S1be8X1beaS1bedX1beeS1befX1bf4O1c24S1c2cX" +
                "1c34S1c36X1c38O1cd0X1cd3O1cd4X1ce1S1ce2X1ce9O1cedX1ceeO1cf4X1cf5O1cf7S1cf8X1cfaO1dc0X1e00O200bC200cE" +
                "200dZ200eC2010O2028C202fO203cG203dO2049G204aO2060C2070O20d0X20f1O2122G2123O2139G213aO2194G219aO21a9G" +
                "21abO231aG231cO2328G2329O2388G2389O23cfG23d0O23e9G23f4O23f8G23fbO24c2G24c3O25aaG25acO25b6G25b7O25c0G" +
                "25c1O25fbG25ffO2600G2606O2607G2613O2614G2686O2690G2706O2708G2713O2714G2715O2716G2717O271dG271eO2721G" +
                "2722O2728G2729O2733G2735O2744G2745O2747G2748O274cG274dO274eG274fO2753G2756O2757G2758O2763G2768O2795G" +
                "2798O27a1G27a2O27b0G27b1O27bfG27c0O2934G2936O2b05G2b08O2b1bG2b1dO2b50G2b51O2b55G2b56O2cefX2cf2O2d7fX" +
                "2d80O2de0X2e00O302aX3030G3031O303dG303eO3099X309bO3297G3298O3299G329aOa66fXa673Oa674Xa67eOa69eXa6a0O" +
                "a6f0Xa6f2Oa802Xa803Oa806Xa807Oa80bXa80cOa823Sa825Xa827Sa828Oa82cXa82dOa880Sa882Oa8b4Sa8c4Xa8c6Oa8e0X" +
                "a8f2Oa8ffXa900Oa926Xa92eOa947Xa952Sa953Xa954Oa960La97dOa980Xa983Sa984Oa9b3Xa9b4Sa9b6Xa9baSa9bcXa9beS" +
                "a9c0Xa9c1Oa9e5Xa9e6Oaa29Xaa2fSaa31Xaa33Saa35Xaa37Oaa43Xaa44Oaa4cXaa4dSaa4eOaa7cXaa7dOaab0Xaab1Oaab2X" +
                "aab5Oaab7Xaab9OaabeXaac0Oaac1Xaac2OaaebSaaecXaaeeSaaf0Oaaf5Saaf6Xaaf7Oabe3Sabe5Xabe6Sabe8Xabe9SabebO" +
                "abecSabedXabeeOac00Hd7a4Od7b0Vd7c7Od7cbTd7fcOfb1eXfb1fOfe00Xfe10Ofe20Xfe30OfeffCff00Off9eXffa0Offf0C" +
                "fffcO101fdX101feO102e0X102e1O10376X1037bO10a01X10a04O10a05X10a07O10a0cX10a10O10a38X10a3bO10a3fX10a40" +
                "O10ae5X10ae7O10d24X10d28O10d69X10d6eO10eabX10eadO10efcX10f00O10f46X10f51O10f82X10f86O11000S11001X110" +
                "02S11003O11038X11047O11070X11071O11073X11075O1107fX11082S11083O110b0S110b3X110b7S110b9X110bbO110bdP1" +
                "10beO110c2X110c3O110cdP110ceO11100X11103O11127X1112cS1112dX11135O11145S11147O11173X11174O11180X11182" +
                "S11183O111b3S111b6X111bfS111c0X111c1O111c2P111c4O111c9X111cdO111ceS111cfX111d0O1122cS1122fX11232S112" +
                "34X11238O1123eX1123fO11241X11242O112dfX112e0S112e3X112ebO11300X11302S11304O1133bX1133dO1133eX1133fS1" +
                "1340X11341S11345O11347S11349O1134bS1134dX1134eO11357X11358O11362S11364O11366X1136dO11370X11375O113b8" +
                "X113b9S113bbX113c1O113c2X113c3O113c5X113c6O113c7X113caS113cbO113ccS113ceX113d1P113d2X113d3O113e1X113" +
                "e3O11435S11438X11440S11442X11445S11446X11447O1145eX1145fO114b0X114b1S114b3X114b9S114baX114bbS114bdX1" +
                "14beS114bfX114c1S114c2X114c4O115afX115b0S115b2X115b6O115b8S115bcX115beS115bfX115c1O115dcX115deO11630" +
                "S11633X1163bS1163dX1163eS1163fX11641O116abX116acS116adX116aeS116b0X116b8O1171dX1171eS1171fX11720O117" +
                "22X11726S11727X1172cO1182cS1182fX11838S11839X1183bO11930X11931S11936O11937S11939O1193bX1193fP11940S1" +
                "1941P11942S11943X11944O119d1S119d4X119d8O119daX119dcS119e0X119e1O119e4S119e5O11a01X11a0bO11a33X11a39" +
                "S11a3aP11a3bX11a3fO11a47X11a48O11a51X11a57S11a59X11a5cO11a84P11a8aX11a97S11a98X11a9aO11c2fS11c30X11c" +
                "37O11c38X11c3eS11c3fX11c40O11c92X11ca8O11ca9S11caaX11cb1S11cb2X11cb4S11cb5X11cb7O11d31X11d37O11d3aX1" +
                "1d3bO11d3cX11d3eO11d3fX11d46P11d47X11d48O11d8aS11d8fO11d90X11d92O11d93S11d95X11d96S11d97X11d98O11ef3" +
                "X11ef5S11ef7O11f00X11f02P11f03S11f04O11f34S11f36X11f3bO11f3eS11f40X11f43O11f5aX11f5bO13430C13440X134" +
                "41O13447X13456O1611eX1612aS1612dX16130O16af0X16af5O16b30X16b37O16d63V16d64O16d67V16d6bO16f4fX16f50O1" +
                "6f51S16f88O16f8fX16f93O16fe4X16fe5O16ff0X16ff2O1bc9dX1bc9fO1bca0C1bca4O1cf00X1cf2eO1cf30X1cf47O1d165" +
                "X1d16aO1d16dX1d173C1d17bX1d183O1d185X1d18cO1d1aaX1d1aeO1d242X1d245O1da00X1da37O1da3bX1da6dO1da75X1da" +
                "76O1da84X1da85O1da9bX1daa0O1daa1X1dab0O1e000X1e007O1e008X1e019O1e01bX1e022O1e023X1e025O1e026X1e02bO1" +
                "e08fX1e090O1e130X1e137O1e2aeX1e2afO1e2ecX1e2f0O1e4ecX1e4f0O1e5eeX1e5f0O1e8d0X1e8d7O1e944X1e94bO1f000" +
                "G1f100O1f10dG1f110O1f12fG1f130O1f16cG1f172O1f17eG1f180O1f18eG1f18fO1f191G1f19bO1f1adG1f1e6I1f200O1f2" +
                "01G1f210O1f21aG1f21bO1f22fG1f230O1f232G1f23bO1f23cG1f240O1f249G1f3fbX1f400G1f53eO1f546G1f650O1f680G1" +
                "f700O1f774G1f780O1f7d5G1f800O1f80cG1f810O1f848G1f850O1f85aG1f860O1f888G1f890O1f8aeG1f900O1f90cG1f93b" +
                "O1f93cG1f946O1f947G1fb00O1fc00G1fffeOe0000Ce0020Xe0080Ce0100Xe01f0Ce1000O"

        private val starts: IntArray
        private val classes: ByteArray
        private val low = ByteArray(0x800) // direct lookup below U+0800 (Latin incl. Vietnamese, combining marks)

        init {
            val st = IntArray(TABLE.length)
            val cl = ByteArray(TABLE.length)
            var count = 0
            var value = 0
            for (ch in TABLE) {
                when (ch) {
                    in '0'..'9' -> value = value * 16 + (ch - '0')
                    in 'a'..'f' -> value = value * 16 + (ch - 'a' + 10)
                    else -> {
                        st[count] = value
                        cl[count] = letterClass(ch).toByte()
                        count++
                        value = 0
                    }
                }
            }
            starts = st.copyOf(count)
            classes = cl.copyOf(count)
            for (cp in low.indices) low[cp] = lookup(cp).toByte()
        }

        private fun letterClass(letter: Char): Int = when (letter) {
            'O' -> OTHER
            'C' -> CONTROL
            'R' -> CR
            'N' -> LF
            'E' -> EXTEND
            'X' -> EXTEND_INCB
            'K' -> LINKER
            'Z' -> ZWJ
            'I' -> REGIONAL
            'P' -> PREPEND
            'S' -> SPACING_MARK
            'L' -> L
            'V' -> V
            'T' -> T
            'H' -> HANGUL
            'G' -> PICTOGRAPHIC
            'Q' -> CONSONANT
            else -> error("Grapheme table: unknown class $letter")
        }

        private fun lookup(cp: Int): Int {
            var lo = 0
            var hi = starts.size - 1
            while (lo < hi) {
                val mid = (lo + hi + 1) ushr 1
                if (starts[mid] <= cp) lo = mid else hi = mid - 1
            }
            return classes[lo].toInt()
        }

        fun classOf(cp: Int): Int {
            if (cp < low.size) return low[cp].toInt()
            val c = lookup(cp)
            return if (c != HANGUL) c else if ((cp - 0xAC00) % 28 == 0) LV else LVT
        }

        private fun isExtend(c: Int) = c == EXTEND || c == EXTEND_INCB || c == LINKER

        /** True when a cluster boundary lies before position [i] of [c] (the classes of the code points). */
        fun isBoundary(c: IntArray, i: Int): Boolean {
            val a = c[i - 1]
            val b = c[i]
            if (a == CR && b == LF) return false // GB3
            if (a == CONTROL || a == CR || a == LF) return true // GB4
            if (b == CONTROL || b == CR || b == LF) return true // GB5
            if (a == L && (b == L || b == V || b == LV || b == LVT)) return false // GB6
            if ((a == LV || a == V) && (b == V || b == T)) return false // GB7
            if ((a == LVT || a == T) && b == T) return false // GB8
            if (isExtend(b) || b == ZWJ || b == SPACING_MARK) return false // GB9, GB9a
            if (a == PREPEND) return false // GB9b
            if (b == CONSONANT && conjunct(c, i)) return false // GB9c
            if (a == ZWJ && b == PICTOGRAPHIC && emojiSequence(c, i)) return false // GB11
            if (a == REGIONAL && b == REGIONAL && regionalRun(c, i) % 2 == 1) return false // GB12, GB13
            return true
        }

        /** GB9c: Consonant [Extend Linker]* Linker [Extend Linker]* x Consonant. */
        private fun conjunct(c: IntArray, i: Int): Boolean {
            var linker = false
            var j = i - 1
            while (j >= 0) {
                when (c[j]) {
                    LINKER -> linker = true
                    EXTEND_INCB, ZWJ -> {}
                    CONSONANT -> return linker
                    else -> return false
                }
                j--
            }
            return false
        }

        /** GB11: Extended_Pictographic Extend* ZWJ x Extended_Pictographic. */
        private fun emojiSequence(c: IntArray, i: Int): Boolean {
            var j = i - 2
            while (j >= 0 && isExtend(c[j])) j--
            return j >= 0 && c[j] == PICTOGRAPHIC
        }

        /** Regional indicators right before position [i]. */
        private fun regionalRun(c: IntArray, i: Int): Int {
            var j = i - 1
            while (j >= 0 && c[j] == REGIONAL) j--
            return i - 1 - j
        }
    }

    /** Open-addressing Long -> Int map without boxing; [get] returns -1 when absent, [put] overwrites. */
    private class LongIntMap(expected: Int) {
        private val mask: Int
        private val keys: LongArray
        private val values: IntArray
        private val used: BooleanArray

        init {
            var capacity = 16
            while (capacity < expected * 2) capacity = capacity shl 1
            mask = capacity - 1
            keys = LongArray(capacity)
            values = IntArray(capacity)
            used = BooleanArray(capacity)
        }

        private fun slot(key: Long): Int = ((key * -0x61c8864680b583ebL) ushr 32).toInt() and mask

        fun put(key: Long, value: Int) {
            var i = slot(key)
            while (used[i] && keys[i] != key) i = (i + 1) and mask
            keys[i] = key
            values[i] = value
            used[i] = true
        }

        fun get(key: Long): Int {
            var i = slot(key)
            while (used[i]) {
                if (keys[i] == key) return values[i]
                i = (i + 1) and mask
            }
            return -1
        }
    }

    /** Binary min-heap of `rank shl 32 or position`: tokenizers' `Merge` order (lowest rank, then leftmost). */
    private class MergeQueue(capacity: Int) {
        private var heap = LongArray(maxOf(capacity, 4))
        var size = 0
            private set

        fun push(rank: Int, pos: Int) {
            if (size == heap.size) heap = heap.copyOf(size * 2)
            val v = (rank.toLong() shl 32) or pos.toLong()
            var i = size++
            while (i > 0) {
                val parent = (i - 1) ushr 1
                if (heap[parent] <= v) break
                heap[i] = heap[parent]
                i = parent
            }
            heap[i] = v
        }

        fun pop(): Long {
            val top = heap[0]
            val last = heap[--size]
            if (size > 0) {
                var i = 0
                while (true) {
                    var child = 2 * i + 1
                    if (child >= size) break
                    if (child + 1 < size && heap[child + 1] < heap[child]) child++
                    if (heap[child] >= last) break
                    heap[i] = heap[child]
                    i = child
                }
                heap[i] = last
            }
            return top
        }
    }

    private class IntBuilder(capacity: Int) {
        private var data = IntArray(maxOf(capacity, 8))
        private var size = 0

        fun add(v: Int) {
            if (size == data.size) data = data.copyOf(size * 2)
            data[size++] = v
        }

        fun addAll(v: IntArray) {
            if (size + v.size > data.size) data = data.copyOf(maxOf(size * 2, size + v.size))
            v.copyInto(data, size)
            size += v.size
        }

        fun toArray(): IntArray = data.copyOf(size)
    }
}

/**
 * Core's `phase02/validation.remove_prefix`: drops "<language>:" at the very start of the decoded text, then at most
 * one following space; nothing else is changed (a prefix later in the text stays).
 */
fun removeOutputPrefix(text: String, language: String): String {
    val prefix = "$language:"
    if (!text.startsWith(prefix)) return text
    val rest = text.substring(prefix.length)
    return if (rest.startsWith(' ')) rest.substring(1) else rest
}
