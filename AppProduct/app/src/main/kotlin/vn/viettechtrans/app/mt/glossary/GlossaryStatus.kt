package vn.viettechtrans.app.mt.glossary

import java.security.MessageDigest
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.Json
import vn.viettechtrans.app.mt.MtPackageManifestV3

/**
 * Whether lookups can run. Core 9 (docs/phase02/current/GLOSSARY.md, "Bộ tìm đơn giản"): when lookup is on and the
 * package is missing, broken or has the wrong hash, say clearly that lookup is unavailable instead of returning an
 * empty list as if it had run. The translation is shown either way; a lookup problem never changes it.
 */
sealed interface GlossaryStatus {
    /** [sha256]: of the bundle bytes, equal to the MT manifest's `glossary.sha256` (written into the query trace). */
    data class Ready(
        val glossary: Glossary,
        val sha256: String,
        /** What sentences are looked up in: [glossary] plus the app's own term notes (DR-13), when they could be read. */
        val lookup: TermLookup = TermLookup(glossary),
    ) : GlossaryStatus

    /** [reason]: Vietnamese, shown after "Không tra được thuật ngữ IT: ". */
    data class Unavailable(val reason: String) : GlossaryStatus

    val glossaryOrNull: Glossary? get() = (this as? Ready)?.glossary
}

/** Loads the glossary of the MT package and checks it against the manifest before any lookup (DR-12 §7.4). */
object GlossaryLoader {
    private val json = Json { ignoreUnknownKeys = true }

    @Serializable
    private class ManifestGlossary(val glossary: MtPackageManifestV3.Glossary? = null)

    /**
     * [manifest]: the text of `assets/mt/manifest.json`; [read]: the bytes of a file of the package by its name in the
     * manifest (null when absent). Reads the file the manifest's `glossary.file` names, then checks it as [load].
     */
    fun loadFrom(manifest: String?, read: (String) -> ByteArray?): GlossaryStatus {
        val file = manifest?.let { fileOf(it) }
        if (file != null && (file.isEmpty() || '/' in file || '\\' in file || file.startsWith("."))) {
            return GlossaryStatus.Unavailable("tên tệp bộ thuật ngữ không hợp lệ ($file)")
        }
        return load(manifest, file?.let(read))
    }

    private fun fileOf(manifest: String): String? = try {
        json.decodeFromString(ManifestGlossary.serializer(), manifest).glossary?.file
    } catch (e: Exception) {
        null
    }

    /**
     * [manifest]: the text of `assets/mt/manifest.json`; [bundle]: the bytes of the file its `glossary.file` names (null
     * when either is absent). Checks the SHA-256 against `glossary.sha256`, then the bundle (schema, kind, entries) and
     * its version, revision, completeness and entry count against the manifest.
     */
    fun load(manifest: String?, bundle: ByteArray?): GlossaryStatus {
        if (manifest == null) return GlossaryStatus.Unavailable("chưa có gói dịch")
        val expected = try {
            json.decodeFromString(ManifestGlossary.serializer(), manifest).glossary
        } catch (e: Exception) {
            return GlossaryStatus.Unavailable("không đọc được manifest của gói dịch")
        } ?: return GlossaryStatus.Unavailable("gói dịch không có bộ thuật ngữ")
        if (bundle == null) return GlossaryStatus.Unavailable("thiếu tệp ${expected.file}")
        val sha = MessageDigest.getInstance("SHA-256").digest(bundle).joinToString("") { "%02x".format(it) }
        if (sha != expected.sha256) return GlossaryStatus.Unavailable("bộ thuật ngữ khác bản đã kiểm (sai SHA-256)")
        val glossary = try {
            Glossary.parse(bundle.decodeToString())
        } catch (e: Exception) {
            return GlossaryStatus.Unavailable("bộ thuật ngữ hỏng (${e.message ?: e.javaClass.simpleName})")
        }
        val mismatch = listOfNotNull(
            "version".takeIf { expected.version != null && expected.version != glossary.version },
            "revision".takeIf { expected.revision != null && expected.revision != glossary.revision },
            "complete".takeIf { expected.complete != null && expected.complete != glossary.complete },
            "entries".takeIf { expected.entries != null && expected.entries != glossary.entries.size },
        )
        if (mismatch.isNotEmpty()) return GlossaryStatus.Unavailable("bộ thuật ngữ khác manifest (${mismatch.joinToString(", ")})")
        return GlossaryStatus.Ready(glossary, sha)
    }
}
