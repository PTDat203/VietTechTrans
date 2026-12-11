package vn.viettechtrans.app.mt.t5

import java.io.File
import java.text.Normalizer
import java.util.Locale
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.boolean
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Assume.assumeTrue
import org.junit.Test

/**
 * The Kotlin tokenizer must give exactly what Hugging Face `T5TokenizerFast` (Core 9th A10/10 candidate) gives on every
 * row of .cache/mt/fixtures/t5_tokenizer.jsonl: edge cases, General Validation, every 4th IT Validation sentence, golden
 * prompts, normalizer probes (every code point, grapheme-cluster rules), vocabulary and fuzz rows, and decode rows.
 * Fixtures and the exported tokenizer files come from `python -I tools/mt/t5_tokenizer_fixtures.py` (not in git, like the
 * model): the parity tests are skipped on a clean clone. Unit tests run with the app module as working directory.
 */
class T5TokenizerParityTest {
    @Test
    fun encodeMatchesHuggingFace() {
        requireFixtures()
        val mismatches = mutableListOf<String>()
        val byKind = sortedMapOf<String, Int>()
        for (row in rows.filter { "ids" in it }) {
            val kind = row["kind"]?.jsonPrimitive?.content ?: "?"
            byKind[kind] = (byKind[kind] ?: 0) + 1
            val text = row.getValue("text").jsonPrimitive.content
            val expected = ints(row, "ids")
            val actual = tokenizer.encode(text)
            if (!expected.contentEquals(actual)) {
                val at = (0 until minOf(expected.size, actual.size)).firstOrNull { expected[it] != actual[it] } ?: minOf(expected.size, actual.size)
                mismatches += "[$kind] ${escape(text)}\n    first difference at $at: hf=${expected.drop(at).take(8)} kt=${actual.drop(at).take(8)}"
            }
        }
        val count = byKind.values.sum()
        println("T5TokenizerParityTest encode: ${count - mismatches.size}/$count rows equal $byKind")
        assertTrue("no encode rows", count > 0)
        assertEquals("encode: ${mismatches.size}/$count mismatches\n" + mismatches.take(10).joinToString("\n"), 0, mismatches.size)
    }

    @Test
    fun decodeMatchesHuggingFace() {
        requireFixtures()
        val mismatches = mutableListOf<String>()
        var count = 0
        for (row in rows.filter { "decode_ids" in it }) {
            count++
            val ids = ints(row, "decode_ids")
            val expected = row.getValue("text").jsonPrimitive.content
            val actual = tokenizer.decode(ids)
            if (expected != actual) {
                mismatches += "[${row["kind"]?.jsonPrimitive?.content}] ids=${ids.take(12)}\n    hf=${escape(expected)}\n    kt=${escape(actual)}"
            }
        }
        println("T5TokenizerParityTest decode: ${count - mismatches.size}/$count rows equal")
        assertTrue("no decode rows", count > 0)
        assertEquals("decode: ${mismatches.size}/$count mismatches\n" + mismatches.take(10).joinToString("\n"), 0, mismatches.size)
    }

    /**
     * [T5Tokenizer.unreadable] agrees with [T5Tokenizer.encode] on every encode row (every code point probe included).
     * [T5Tokenizer.Unreadable.all] is empty iff the ids hold no `<unk>`, and every cluster it names encodes to a `<unk>`
     * on its own (a cluster is normalized alone in context too). [T5Tokenizer.Unreadable.content] is the part of it that
     * loses more than marks that change drawing ([T5Tokenizer.drawingOnly]: emoji style, keycap frame, ZWJ): when it is
     * empty, the text without those marks encodes with no `<unk>`. [T5Tokenizer.Unreadable.rewritten] names other
     * clusters: none of them encodes to `<unk>`, and none comes back from decoding its own ids ("…" decodes as "...").
     * Rows that type the special token `<unk>` itself are left out.
     */
    @Test
    fun unreadableNamesExactlyWhatEncodeTurnsIntoUnk() {
        requireFixtures()
        fun hasUnk(s: String) = tokenizer.encode(s).contains(tokenizer.unkId)
        fun withoutDrawingMarks(s: String) = buildString {
            s.codePoints().forEach { if (!T5Tokenizer.drawingOnly(it)) appendCodePoint(it) }
        }
        val mismatches = mutableListOf<String>()
        var count = 0
        var withUnk = 0
        var drawingOnlyUnk = 0
        var withRewritten = 0
        fun roundTrips(c: String) = tokenizer.decode(intArrayOf(tokenizer.padId) + tokenizer.encode(c)).contains(c)
        for (row in rows.filter { "ids" in it }) {
            val text = row.getValue("text").jsonPrimitive.content
            if (text.contains("<unk>")) continue
            count++
            val found = tokenizer.unreadable(text)
            val unk = hasUnk(text)
            if (unk) withUnk++
            if (unk && found.content.isEmpty()) drawingOnlyUnk++
            if (found.rewritten.isNotEmpty()) withRewritten++
            val agrees = found.all.isNotEmpty() == unk && found.all.all(::hasUnk) &&
                found.content.all { it in found.all } &&
                (found.content.isNotEmpty() || !hasUnk(withoutDrawingMarks(text))) &&
                found.rewritten.none { it in found.all || hasUnk(it) || roundTrips(it) }
            if (!agrees) {
                mismatches += "${escape(text)} -> ${found.all.map(::escape)} / content ${found.content.map(::escape)} " +
                    "/ rewritten ${found.rewritten.map(::escape)} (encode has <unk>: $unk; readable alone: " +
                    "${found.all.filterNot(::hasUnk).map(::escape)})"
            }
        }
        println(
            "T5TokenizerParityTest unreadable: ${count - mismatches.size}/$count rows agree with encode " +
                "($withUnk rows with <unk>, $drawingOnlyUnk of them for drawing marks only; $withRewritten rows with rewritten characters)",
        )
        assertTrue("no rows with <unk> in the fixtures", withUnk > 0)
        assertEquals("unreadable: ${mismatches.size}/$count mismatches\n" + mismatches.take(10).joinToString("\n"), 0, mismatches.size)

        val symbols = listOf("\u20AB", "\u00D7", "\u00B0", "\u00B1", "\u00FC", "\uD83D\uDC4D", "\u2014", "\u2103")
        assertEquals(
            T5Tokenizer.Unreadable(symbols, symbols),
            tokenizer.unreadable("Giá 500.000\u20AB, 3\u00D74, 25\u00B0C \u00B1 2, café, M\u00FCller \uD83D\uDC4D \u2014 ok, 30\u2103 <unk> <extra_id_0>"),
        )
        // Read, but as other characters: "…" as "...", "™" as "TM", "²" as "2"; no output writes them as typed.
        assertEquals(
            T5Tokenizer.Unreadable(emptyList(), emptyList(), listOf("\u2026", "\u2122", "\u00B2")),
            tokenizer.unreadable("Tiếng Việt có dấu: Ỹ ỹ Ặ ặ Đ đ; ASCII ~`!@#\$%^&*()_+{}|:\"<>? \u2013 \u2019 \u201C \u201D \u2026 \u2122 \u00B2"),
        )
        assertEquals(
            T5Tokenizer.Unreadable(emptyList(), emptyList(), listOf("\u2026", "\uFB01", "\uFF21")),
            tokenizer.unreadable("Gọi fetch(\u2026) trong \uFB01le \uFF21 rồi chạy"),
        )
        // "▁" is the vocabulary's word mark: read as a space, like a zero-width or no-break space, and never written back.
        assertEquals(
            T5Tokenizer.Unreadable(emptyList(), emptyList(), listOf("\u2581", "\u200B", "\u00A0")),
            tokenizer.unreadable("Dùng s.replace('\u2581', ' ') cho a\u200Bb và 10\u00A0km"),
        )
        // Only the drawing is lost (keycap frame, emoji style, ZWJ, grapheme joiner, circle): the 2, i, t, a, 1, #, A are
        // read, so R08 ignores them; R12 still names them, since no output can put the marks back into a literal.
        assertEquals(
            T5Tokenizer.Unreadable(
                listOf("2\uFE0F\u20E3", "\u2139\uFE0F", "t\u200D", "a\u034F", "1\uFE0E", "#\uFE0F\u20E3", "A\u20DD"),
                emptyList(),
            ),
            tokenizer.unreadable("Bước 2\uFE0F\u20E3: mở \u2139\uFE0F Việt\u200DNam a\u034Fb 1\uFE0E #\uFE0F\u20E3 A\u20DD"),
        )
        // An emoji keeps its skin tone or style mark in the cluster; a lost diacritic or strike-through still counts.
        val thumb = "\uD83D\uDC4D\uD83C\uDFFD"
        assertEquals(
            T5Tokenizer.Unreadable(
                listOf(thumb, "\u2764\uFE0F", "\u00A9\uFE0F", "\u2122\uFE0F", "x\u0336", "\u1E8D"),
                listOf(thumb, "\u2764\uFE0F", "\u00A9\uFE0F", "x\u0336", "\u1E8D"),
            ),
            tokenizer.unreadable("$thumb ok \u2764\uFE0F \u00A9\uFE0F \u2122\uFE0F x\u0336 \u1E8D q\u0301"),
        )
    }

    /**
     * The other way round: every character that [T5Tokenizer.unreadable] does not name comes back as typed when the ids
     * of "a", it, "b" are decoded (compared in NFC). Scans the BMP, the emoji planes and the variation selectors.
     */
    @Test
    fun everyCharacterLeftUnnamedComesBackAsTyped() {
        requireFixtures()
        val silent = mutableListOf<String>()
        var named = 0
        for (cp in (0x20..0xFFFF) + (0x1F000..0x1FFFF) + (0xE0000..0xE01EF)) {
            if (cp in 0xD800..0xDFFF) continue
            val s = "a" + String(Character.toChars(cp)) + "b"
            val found = tokenizer.unreadable(s)
            if (found.all.isNotEmpty() || found.rewritten.isNotEmpty()) {
                named++
                continue
            }
            val back = tokenizer.decode(intArrayOf(tokenizer.padId) + tokenizer.encode(s))
            if (!Normalizer.normalize(back, Normalizer.Form.NFC).contains(Normalizer.normalize(s, Normalizer.Form.NFC))) {
                silent += String.format(Locale.ROOT, "U+%04X -> %s", cp, escape(back))
            }
        }
        println("T5TokenizerParityTest scan: $named characters named, ${silent.size} changed but not named")
        assertTrue("no character named", named > 0)
        assertEquals("changed but not named: $silent", emptyList<String>(), silent)
    }

    /** The marks [T5Tokenizer.drawingOnly] lists only change drawing; a frame or sign that carries meaning is not one. */
    @Test
    fun drawingOnlyLeavesOutMarksThatCarryMeaning() {
        for (cp in listOf(0xFE0E, 0xFE0F, 0xE0100, 0x200C, 0x200D, 0x034F, 0x1F3FB, 0x1F3FF, 0xE0067, 0xE007F, 0x20DD, 0x20DE, 0x20DF, 0x20E2, 0x20E3, 0x20E4)) {
            assertTrue(String.format(Locale.ROOT, "U+%04X", cp), T5Tokenizer.drawingOnly(cp))
        }
        // The prohibition slash of "P⃠", the Cyrillic number signs, an arrow above, accents, strike-through, soft hyphen.
        for (cp in listOf(0x20E0, 0x0488, 0x0489, 0x20E1, 0x0301, 0x0323, 0x0336, 0x00AD, 0x200B)) {
            assertFalse(String.format(Locale.ROOT, "U+%04X", cp), T5Tokenizer.drawingOnly(cp))
        }
    }

    @Test
    fun loadsTheExportedIds() {
        requireFixtures()
        val meta = Json.parseToJsonElement(File(dir, "meta.json").readText()).jsonObject
        assertEquals(meta.getValue("vocab_size").jsonPrimitive.int, tokenizer.vocabSize)
        assertEquals(listOf(0, 1, 2), listOf(tokenizer.padId, tokenizer.eosId, tokenizer.unkId))
        assertEquals(" {2,}", meta.getValue("replace_pattern").jsonPrimitive.content)
        // Generated ids with a leading decoder start (pad) and </s> decode like Core: prefix kept, then removed.
        val ids = tokenizer.encode("vi: Xin chào")
        assertEquals(tokenizer.eosId, ids.last())
        assertEquals("vi: Xin chào", tokenizer.decode(intArrayOf(tokenizer.padId) + ids))
        assertEquals("Xin chào", removeOutputPrefix(tokenizer.decode(intArrayOf(tokenizer.padId) + ids), "vi"))
    }

    /**
     * A 500-character input must stay in the few-ms range on a phone (the desktop JVM is several times faster). Timed on
     * a freshly loaded tokenizer, so words are not in its cache yet; the shared instance only warms up the JIT.
     */
    @Test
    fun encodesLongInputQuickly() {
        requireFixtures()
        val sentences = rows.filter { it["kind"]?.jsonPrimitive?.content == "it_validation" }
            .map { it.getValue("text").jsonPrimitive.content.removePrefix("en: ").removePrefix("vi: ") }
        fun inputs(from: Int, count: Int) = (from until from + count).map { i ->
            val sb = StringBuilder(if (i % 2 == 0) "en: " else "vi: ")
            var k = i * 5
            while (sb.length < 500) sb.append(sentences[k++ % sentences.size]).append(' ')
            sb.substring(0, 500)
        }
        inputs(0, 200).forEach { tokenizer.encode(it) } // JIT warm-up
        val loadStart = System.nanoTime()
        val fresh = load(dir)
        val loadMs = (System.nanoTime() - loadStart) / 1e6
        val timed = inputs(1000, 200)
        val start = System.nanoTime()
        timed.forEach { fresh.encode(it) }
        val msPerInput = (System.nanoTime() - start) / 1e6 / timed.size
        println("T5TokenizerParityTest: %.3f ms per new 500-character input, load %.0f ms (desktop JVM)".format(msPerInput, loadMs))
        assertTrue("encode took $msPerInput ms per 500-character input", msPerInput < 20.0)
    }

    @Test
    fun removeOutputPrefixMatchesCore() {
        assertEquals("Xin chào", removeOutputPrefix("vi: Xin chào", "vi"))
        assertEquals("Xin", removeOutputPrefix("vi:Xin", "vi"))
        assertEquals(" hai", removeOutputPrefix("vi:  hai", "vi"))
        assertEquals("en: x", removeOutputPrefix("en: x", "vi"))
        assertEquals("Hello", removeOutputPrefix("en: Hello", "en"))
        assertEquals("", removeOutputPrefix("vi:", "vi"))
        assertEquals("", removeOutputPrefix("vi: ", "vi"))
        assertEquals("vi: x", removeOutputPrefix("vi: vi: x", "vi")) // removed once
        assertEquals("Xin vi: chào", removeOutputPrefix("Xin vi: chào", "vi")) // only at the start
        assertEquals(" vi: x", removeOutputPrefix(" vi: x", "vi"))
        assertEquals("VI: x", removeOutputPrefix("VI: x", "vi"))
        assertEquals("\tx", removeOutputPrefix("vi:\tx", "vi")) // only a plain space is dropped
        assertEquals("", removeOutputPrefix("", "vi"))
    }

    private fun requireFixtures() = assumeTrue(
        "T5 tokenizer fixtures missing: run python -I tools/mt/t5_tokenizer_fixtures.py",
        File(dir, "meta.json").isFile && fixture.isFile,
    )

    companion object {
        private val dir = File("../.cache/mt/fixtures/t5_tokenizer")
        private val fixture = File("../.cache/mt/fixtures/t5_tokenizer.jsonl")

        val tokenizer: T5Tokenizer by lazy { load(dir) }

        val rows: List<JsonObject> by lazy {
            fixture.readLines(Charsets.UTF_8).filter { it.isNotBlank() }.map { Json.parseToJsonElement(it).jsonObject }
        }

        /** Loads the files `export_tokenizer_files` wrote, the way the package loader does from manifest.json. */
        fun load(dir: File): T5Tokenizer {
            val meta = Json.parseToJsonElement(File(dir, "meta.json").readText()).jsonObject
            val specials = meta.getValue("special_tokens").jsonArray.map {
                val o = it.jsonObject
                T5Tokenizer.SpecialToken(o.getValue("id").jsonPrimitive.int, o.getValue("content").jsonPrimitive.content)
            }
            return T5Tokenizer.load(
                vocab = File(dir, "vocab.txt").readBytes(),
                merges = File(dir, "merges.txt").readBytes(),
                charsmap = File(dir, "charsmap.bin").readBytes(),
                specialTokens = specials,
                padId = meta.getValue("pad_id").jsonPrimitive.int,
                eosId = meta.getValue("eos_id").jsonPrimitive.int,
                unkId = meta.getValue("unk_id").jsonPrimitive.int,
                fuseUnk = meta.getValue("fuse_unk").jsonPrimitive.boolean,
            )
        }

        private fun ints(o: JsonObject, key: String): IntArray = o.getValue(key).jsonArray.map { it.jsonPrimitive.int }.toIntArray()

        /** Fixture text with control/format/combining characters made visible, shortened. */
        private fun escape(s: String): String {
            val sb = StringBuilder()
            var i = 0
            while (i < s.length && sb.length < 160) {
                val cp = s.codePointAt(i)
                i += Character.charCount(cp)
                val type = Character.getType(cp)
                val visible = cp in 0x20..0x7E || (cp > 0x7F && type != Character.CONTROL.toInt() && type != Character.FORMAT.toInt() &&
                    type != Character.NON_SPACING_MARK.toInt() && type != Character.ENCLOSING_MARK.toInt() &&
                    type != Character.SPACE_SEPARATOR.toInt() && type != Character.SURROGATE.toInt() && type != Character.UNASSIGNED.toInt())
                if (visible) sb.appendCodePoint(cp) else sb.append("\\u{%X}".format(cp))
            }
            if (i < s.length) sb.append("…(${s.length} chars)")
            return sb.toString()
        }
    }
}
