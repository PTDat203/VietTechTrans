package vn.viettechtrans.app.mt.glossary

import java.security.MessageDigest
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Core 9 (GLOSSARY.md phase 2–4): check schema, hash and version before lookup; a missing, broken or wrongly hashed
 * package makes lookup unavailable instead of giving an empty result.
 */
class GlossaryLoaderTest {
    private val bundle = """
        {"schema_version": 1, "kind": "phase03-glossary-bundle", "version": 50, "complete": false,
         "package_ref": "data/phase01/glossary/r02/package.json",
         "entries": [
           {"language": "en", "term": "router", "translation": "bộ định tuyến", "definition_en": "d", "definition_vi": "đ", "groups": ["it_communication"]},
           {"language": "vi", "term": "bộ định tuyến", "translation": "router", "definition_en": "d", "definition_vi": "đ", "groups": ["it_communication"]}
         ]}
    """.trimIndent().toByteArray()

    private fun sha(b: ByteArray) = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    private fun manifest(sha256: String, extra: String = "\"version\": 50, \"revision\": \"r02\", \"complete\": false, \"entries\": 2") =
        """{"schema_version": "3.0", "other": {"ignored": true}, "glossary": {"file": "glossary.json", "sha256": "$sha256", $extra}}"""

    private fun reason(s: GlossaryStatus) = (s as GlossaryStatus.Unavailable).reason

    @Test
    fun readyWhenHashSchemaAndCountsMatchTheManifest() {
        val s = GlossaryLoader.load(manifest(sha(bundle)), bundle)
        assertTrue(s is GlossaryStatus.Ready)
        s as GlossaryStatus.Ready
        assertEquals(sha(bundle), s.sha256)
        assertEquals("v50/r02", s.glossary.label)
        assertEquals(2, s.glossary.entries.size)
        assertEquals(s.glossary, s.glossaryOrNull)
        // The manifest's optional fields may be absent: then only the hash and the bundle itself are checked.
        assertTrue(GlossaryLoader.load(manifest(sha(bundle), extra = "\"entries\": null"), bundle) is GlossaryStatus.Ready)
    }

    @Test
    fun unavailableWithAReasonOtherwise() {
        assertEquals("chưa có gói dịch", reason(GlossaryLoader.load(null, bundle)))
        assertEquals("không đọc được manifest của gói dịch", reason(GlossaryLoader.load("{not json", bundle)))
        assertEquals("gói dịch không có bộ thuật ngữ", reason(GlossaryLoader.load("""{"schema_version": "2.0"}""", bundle)))
        assertEquals("thiếu tệp glossary.json", reason(GlossaryLoader.load(manifest(sha(bundle)), null)))
        // One changed byte: the hash no longer matches, whatever the content.
        val changed = bundle.copyOf().also { it[it.size - 2] = ' '.code.toByte() }
        assertEquals("bộ thuật ngữ khác bản đã kiểm (sai SHA-256)", reason(GlossaryLoader.load(manifest(sha(bundle)), changed)))
        // Right hash of a broken file (a manifest written for it): still unavailable, never an empty glossary.
        val broken = "{\"schema_version\": 1".toByteArray()
        assertTrue(reason(GlossaryLoader.load(manifest(sha(broken)), broken)).startsWith("bộ thuật ngữ hỏng ("))
        assertEquals(
            "bộ thuật ngữ khác manifest (revision, entries)",
            reason(GlossaryLoader.load(manifest(sha(bundle), extra = "\"version\": 50, \"revision\": \"r03\", \"complete\": false, \"entries\": 3"), bundle)),
        )
        assertEquals(null, GlossaryLoader.load(null, null).glossaryOrNull)
    }

    /** The app reads the file the manifest names, inside the MT package only. */
    @Test
    fun readsTheFileTheManifestNames() {
        val renamed = manifest(sha(bundle)).replace("\"glossary.json\"", "\"glossary_v51.json\"")
        val asked = mutableListOf<String>()
        val s = GlossaryLoader.loadFrom(renamed) { name -> asked += name; if (name == "glossary_v51.json") bundle else null }
        assertTrue(s is GlossaryStatus.Ready)
        assertEquals(listOf("glossary_v51.json"), asked)
        assertEquals("thiếu tệp glossary_v51.json", reason(GlossaryLoader.loadFrom(renamed) { null }))
        for (bad in listOf("../glossary.json", "sub/glossary.json", "a\\\\b.json", ".hidden", "")) {
            val m = manifest(sha(bundle)).replace("\"glossary.json\"", "\"$bad\"")
            assertTrue(bad, reason(GlossaryLoader.loadFrom(m) { bundle }).startsWith("tên tệp bộ thuật ngữ không hợp lệ"))
        }
        assertEquals("chưa có gói dịch", reason(GlossaryLoader.loadFrom(null) { bundle }))
    }
}
