package vn.viettechtrans.app.mt.t5

import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.nio.ByteBuffer
import java.security.MessageDigest
import vn.viettechtrans.app.mt.MtPackageManifest

/**
 * model.onnx in a form ONNX Runtime reads without a Java byte array (T5Engine.Model), for builds where the asset is
 * compressed. The app's build stores mt/model.onnx uncompressed (app/build.gradle.kts, DR-11) and T5Translator maps it
 * straight from the APK; a compressed asset cannot be memory-mapped, so then [extract] copies it out of the APK once,
 * checking the manifest's size and SHA-256 while it writes, and names the copy by that hash, so a new package version
 * gets its own copy and the old one is deleted. [readDirect] is the last resort when the copy cannot be written.
 */
object T5ModelFiles {
    /** Space the copy must leave free on the device, so the model never fills the storage the rest of the app needs. */
    const val FREE_SPACE_MARGIN_BYTES = 100L * 1000 * 1000

    private const val PREFIX = "model-"
    private const val SUFFIX = ".onnx"
    private const val PART = ".part"
    private const val CHUNK = 1 shl 16

    /**
     * The verified copy of [entry] in [dir]: reused when present with the declared size (it only gets its name after
     * the hash check), otherwise written from [open] after deleting every other copy and partial file in [dir].
     * Throws [IOException] when the copy cannot be written (no room, I/O error) and [IllegalStateException] when the
     * bytes differ from the manifest. Serialized: two translators never write the same file.
     */
    @Synchronized
    fun extract(dir: File, entry: MtPackageManifest.FileEntry, open: () -> InputStream): File {
        val target = File(dir, PREFIX + entry.sha256 + SUFFIX)
        if (target.isFile && target.length() == entry.bytes) {
            deleteOthers(dir, keep = target)
            return target
        }
        if (!dir.isDirectory && !dir.mkdirs()) throw IOException("Không tạo được thư mục ${dir.path}")
        deleteOthers(dir, keep = null)
        val needed = entry.bytes + FREE_SPACE_MARGIN_BYTES
        if (dir.usableSpace < needed) {
            throw IOException("Không đủ bộ nhớ trong để chép mô hình dịch: cần ${mb(needed)} MB, còn ${mb(dir.usableSpace)} MB")
        }
        val part = File(dir, target.name + PART)
        try {
            val digest = MessageDigest.getInstance("SHA-256")
            var size = 0L
            open().use { input ->
                FileOutputStream(part).use { out ->
                    val chunk = ByteArray(CHUNK)
                    while (true) {
                        val n = input.read(chunk)
                        if (n < 0) break
                        size += n
                        check(size <= entry.bytes) { "${entry.path} dài hơn manifest (${entry.bytes} B)" }
                        digest.update(chunk, 0, n)
                        out.write(chunk, 0, n)
                    }
                    out.fd.sync()
                }
            }
            verify(entry, size, digest)
            if (!part.renameTo(target)) throw IOException("Không đổi tên được ${part.path}")
        } finally {
            part.delete()
        }
        return target
    }

    /**
     * [entry]'s bytes from [open] in a direct buffer, checked like [extract]: the last resort when the copy cannot be
     * written. On Android a direct buffer lives in the Java heap (non-movable array): the app's largeHeap must hold it
     * while the session is built. An allocation failure becomes an [IOException].
     */
    fun readDirect(entry: MtPackageManifest.FileEntry, open: () -> InputStream): ByteBuffer {
        val buffer = try {
            ByteBuffer.allocateDirect(Math.toIntExact(entry.bytes))
        } catch (e: OutOfMemoryError) {
            throw IOException("Không đủ RAM để nạp mô hình dịch (${mb(entry.bytes)} MB)", e)
        }
        val digest = MessageDigest.getInstance("SHA-256")
        var size = 0L
        open().use { input ->
            val chunk = ByteArray(CHUNK)
            while (true) {
                val n = input.read(chunk)
                if (n < 0) break
                size += n
                check(size <= entry.bytes) { "${entry.path} dài hơn manifest (${entry.bytes} B)" }
                digest.update(chunk, 0, n)
                buffer.put(chunk, 0, n)
            }
        }
        verify(entry, size, digest)
        buffer.flip()
        return buffer
    }

    private fun verify(entry: MtPackageManifest.FileEntry, size: Long, digest: MessageDigest) {
        check(size == entry.bytes) { "${entry.path} ngắn hơn manifest ($size/${entry.bytes} B)" }
        val sha = digest.digest().joinToString("") { "%02x".format(it) }
        check(sha == entry.sha256) { "${entry.path}: sha256 $sha khác manifest ${entry.sha256}" }
    }

    /**
     * Deletes every model copy and partial file in [dir]: the model is mapped from the APK, so a copy left by an earlier
     * build that compressed the asset would only take storage.
     */
    @Synchronized
    fun deleteCopies(dir: File) = deleteOthers(dir, keep = null)

    /** Model copies of other packages and partial files ([keep] excepted). */
    private fun deleteOthers(dir: File, keep: File?) {
        dir.listFiles()?.forEach { f ->
            if (f != keep && f.name.startsWith(PREFIX) && (f.name.endsWith(SUFFIX) || f.name.endsWith(PART))) f.delete()
        }
    }

    private fun mb(bytes: Long) = bytes / 1_000_000
}
