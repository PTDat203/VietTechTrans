package vn.viettechtrans.app.mt.t5

import java.io.ByteArrayInputStream
import java.io.File
import java.io.IOException
import java.security.MessageDigest
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Rule
import org.junit.Test
import org.junit.rules.TemporaryFolder
import vn.viettechtrans.app.mt.MtPackageManifest

/** [T5ModelFiles]: the verified copy of model.onnx out of the APK, reused, replaced and rejected as documented. */
class T5ModelFilesTest {
    @get:Rule
    val tmp = TemporaryFolder()

    private val bytes = ByteArray(300_001) { (it * 31 + 7).toByte() }

    private fun sha256(b: ByteArray) = MessageDigest.getInstance("SHA-256").digest(b).joinToString("") { "%02x".format(it) }

    private fun entry(b: ByteArray = bytes) = MtPackageManifest.FileEntry("model.onnx", b.size.toLong(), sha256(b))

    private val dir by lazy { File(tmp.root, "mt") }

    private fun names() = dir.list().orEmpty().sorted()

    @Test
    fun copiesOnceThenReusesTheCopy() {
        var opens = 0
        val first = T5ModelFiles.extract(dir, entry()) { opens++; ByteArrayInputStream(bytes) }
        assertArrayEquals(bytes, first.readBytes())
        assertEquals("model-${sha256(bytes)}.onnx", first.name)
        val again = T5ModelFiles.extract(dir, entry()) { opens++; ByteArrayInputStream(bytes) }
        assertEquals(first, again)
        assertEquals(1, opens)
        assertEquals(listOf(first.name), names())
    }

    /** A new package version gets its own copy; the old copy and any partial file are deleted. */
    @Test
    fun newModelReplacesOldCopies() {
        val old = T5ModelFiles.extract(dir, entry()) { ByteArrayInputStream(bytes) }
        File(dir, "model-${"0".repeat(64)}.onnx.part").writeBytes(ByteArray(10))
        File(dir, "unrelated.txt").writeText("kept")
        val newer = bytes.copyOf().also { it[0] = (it[0] + 1).toByte() }
        val copy = T5ModelFiles.extract(dir, entry(newer)) { ByteArrayInputStream(newer) }
        assertFalse(old.exists())
        assertArrayEquals(newer, copy.readBytes())
        assertEquals(listOf(copy.name, "unrelated.txt").sorted(), names())
    }

    /** A copy with the right name but the wrong size (interrupted disk write) is written again. */
    @Test
    fun truncatedCopyIsReplaced() {
        dir.mkdirs()
        File(dir, "model-${sha256(bytes)}.onnx").writeBytes(bytes.copyOf(1000))
        val copy = T5ModelFiles.extract(dir, entry()) { ByteArrayInputStream(bytes) }
        assertArrayEquals(bytes, copy.readBytes())
    }

    @Test
    fun bytesThatDifferFromTheManifestAreRejectedAndNotKept() {
        val other = bytes.copyOf().also { it[123] = (it[123] + 1).toByte() }
        val bad = listOf(
            "sha256" to other,
            "ngắn hơn" to bytes.copyOf(bytes.size - 1),
            "dài hơn" to bytes + byteArrayOf(1),
        )
        for ((message, content) in bad) {
            val e = assertThrows(IllegalStateException::class.java) { T5ModelFiles.extract(dir, entry()) { ByteArrayInputStream(content) } }
            assertTrue("$message: ${e.message}", message in e.message.orEmpty())
            assertEquals(emptyList<String>(), names())
            val d = assertThrows(IllegalStateException::class.java) { T5ModelFiles.readDirect(entry()) { ByteArrayInputStream(content) } }
            assertTrue("$message: ${d.message}", message in d.message.orEmpty())
        }
    }

    /** No room: an IOException before anything is read, so T5Translator can fall back to [T5ModelFiles.readDirect]. */
    @Test
    fun noRoomIsAnIOExceptionBeforeReading() {
        val huge = MtPackageManifest.FileEntry("model.onnx", 1L shl 52, sha256(bytes))
        val e = assertThrows(IOException::class.java) { T5ModelFiles.extract(dir, huge) { error("must not read") } }
        assertTrue(e.message.orEmpty().contains("Không đủ bộ nhớ trong"))
    }

    @Test
    fun readDirectGivesTheBytesInADirectBuffer() {
        val buffer = T5ModelFiles.readDirect(entry()) { ByteArrayInputStream(bytes) }
        assertTrue(buffer.isDirect)
        assertEquals(0, buffer.position())
        assertEquals(bytes.size, buffer.remaining())
        assertArrayEquals(bytes, ByteArray(buffer.remaining()).also { buffer.duplicate().get(it) })
    }
}
