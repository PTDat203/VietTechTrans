package vn.viettechtrans.app.mt.t5

import android.content.res.AssetManager
import android.util.Log
import java.io.File
import java.io.IOException
import java.nio.ByteBuffer
import java.nio.channels.FileChannel
import java.util.concurrent.Executors
import java.util.concurrent.RejectedExecutionException
import java.util.concurrent.TimeUnit
import kotlinx.coroutines.CancellationException
import kotlinx.coroutines.Job
import kotlinx.coroutines.asCoroutineDispatcher
import kotlinx.coroutines.currentCoroutineContext
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import vn.viettechtrans.app.mt.Direction
import vn.viettechtrans.app.mt.MtException
import vn.viettechtrans.app.mt.MtPackageManifest
import vn.viettechtrans.app.mt.MtPackageManifestV3
import vn.viettechtrans.app.mt.TranslationResult
import vn.viettechtrans.app.mt.Translator
import vn.viettechtrans.app.mt.TranslatorInfo
import vn.viettechtrans.app.mt.TranslatorKind
import vn.viettechtrans.app.mt.TranslatorStatus

/**
 * The Main-Core MT, Student v2 (Core 9th A10/10, T5), from a schema 3 package in `assets/mt/`
 * (docs/contracts/mt_package_v3.md). One [T5Engine] serves both directions: it is loaded by the first [prepare] or
 * [translate] and freed when no direction is wanted any more (RAM policy). All engine work runs on one "mt" thread,
 * so loading, translating and releasing never overlap. The text the model receives is the user's text after R01 only,
 * behind the direction's input prefix: no rule rewrites it (policy v1, R01/R08).
 */
class T5Translator internal constructor(
    private val manifest: MtPackageManifestV3,
    /** How long a model nobody wants after a partial [release] stays loaded. */
    private val keepAfterPartialReleaseMs: Long,
    /** Builds the engine; runs on the "mt" thread. */
    private val loadEngine: () -> T5Engine,
) : Translator {
    constructor(
        assets: AssetManager,
        manifest: MtPackageManifestV3,
        /**
         * Where model.onnx is copied out of the APK ([T5ModelFiles.extract]) when a build compresses it: the app's
         * no-backup directory. The app's build stores it uncompressed and maps it from the APK instead (DR-11).
         */
        modelDir: File,
        threads: Int = 2,
        /** Literal ranges that R09 never splits (TextRules.literals); none by default. */
        protectedRanges: (String) -> List<IntRange> = { emptyList() },
    ) : this(manifest, KEEP_AFTER_PARTIAL_RELEASE_MS, { AssetModel(assets, manifest, modelDir).engine(threads, protectedRanges) })

    override val info = TranslatorInfo(
        id = "core-mt:${manifest.packageId}",
        kind = TranslatorKind.CORE_MT,
        version = manifest.packageVersion,
        directions = manifest.directions.keys.mapNotNull { id -> Direction.entries.firstOrNull { it.id == id } }.toSet(),
        offlineEvidenceEligible = true,
        artifacts = manifest.files.associate { it.path to it.sha256 },
    )

    private val _status = MutableStateFlow<TranslatorStatus>(TranslatorStatus.NotPrepared)
    override val status: StateFlow<TranslatorStatus> = _status

    /** `<pad>`, `</s>`, `<unk>`, `<extra_id_N>`: T5Tokenizer matches them in the user's text too (contract §5). */
    override val controlTokens: Set<String> = manifest.tokenizer.specialTokens.map { it.content }.toSet()

    private val executor = Executors.newSingleThreadScheduledExecutor { r -> Thread(r, "mt").apply { isDaemon = true } }
    private val dispatcher = executor.asCoroutineDispatcher()

    // Touched on the "mt" thread only.
    private var engine: T5Engine? = null
    private val wanted = HashSet<Direction>()

    override suspend fun prepare(directions: Set<Direction>) = withContext(dispatcher) {
        if (directions.isEmpty()) return@withContext
        directions.forEach { spec(it) }
        wanted += directions
        ensureEngine()
        Unit
    }

    override suspend fun translate(direction: Direction, text: String): TranslationResult {
        val job = currentCoroutineContext()[Job]
        return withContext(dispatcher) {
            val spec = spec(direction)
            wanted += direction
            val engine = ensureEngine()
            val r = try {
                engine.translate(text, spec.inputPrefix, spec.outputPrefix.removeSuffix(":")) {
                    if (job?.isActive == false) throw CancellationException("MT cancelled")
                }
            } catch (e: CancellationException) {
                throw e
            } catch (e: Exception) {
                throw MtException.RuntimeFailure(e)
            }
            TranslationResult(
                r.text,
                mapOf(
                    "encoder_ms" to r.encoderMs, "decoder_ms" to r.decoderMs, "decode_steps" to r.decodeSteps.toLong(),
                    "input_tokens" to r.inputTokens.toLong(), "output_tokens" to r.outputTokens.toLong(), "segments" to r.segments.toLong(),
                    "unfinished_segments" to r.eosFound.count { !it }.toLong(),
                ),
                rawText = r.rawText,
                repeatCleanupApplied = r.repeatCleanupApplied,
                sourceIds = r.sourceIds,
                unfinished = r.unfinished,
                unreadable = r.unreadable,
                unreadableContent = r.unreadableContent,
                rewritten = r.rewritten,
            )
        }
    }

    /**
     * Releasing every direction (app in the background, low memory, DeviceCheck) frees the model at once. Releasing
     * only some keeps it for [KEEP_AFTER_PARTIAL_RELEASE_MS]: TranslatorRegistry.retainOnly releases the old direction
     * just before it prepares the new one when the user swaps directions, and the same model serves both.
     */
    override fun release(directions: Set<Direction>) {
        executor.execute {
            wanted -= directions
            if (wanted.isNotEmpty() || engine == null) return@execute
            if (directions.containsAll(info.directions)) {
                closeEngine()
            } else {
                try {
                    executor.schedule({ if (wanted.isEmpty()) closeEngine() }, keepAfterPartialReleaseMs, TimeUnit.MILLISECONDS)
                } catch (e: RejectedExecutionException) {
                    closeEngine() // close() came right after this release: nothing will want the model again
                }
            }
        }
    }

    override fun close() {
        release(Direction.entries.toSet())
        executor.shutdown()
    }

    private fun spec(direction: Direction): MtPackageManifestV3.DirectionSpec =
        manifest.directions[direction.id] ?: throw MtException.NotReady("Gói MT không có chiều ${direction.id}")

    private fun ensureEngine(): T5Engine {
        engine?.let { return it }
        _status.value = TranslatorStatus.Preparing(null)
        return try {
            loadEngine().also {
                engine = it
                _status.value = TranslatorStatus.Ready
            }
        } catch (e: Exception) {
            _status.value = TranslatorStatus.Unavailable("Không nạp được mô hình dịch: ${e.message}")
            throw MtException.RuntimeFailure(e)
        }
    }

    private fun closeEngine() {
        engine?.close()
        engine = null
        _status.value = TranslatorStatus.NotPrepared
    }

    /** The package's files in the APK: model.onnx never goes through a Java byte array (see [T5Engine.Model]). */
    private class AssetModel(private val assets: AssetManager, private val manifest: MtPackageManifestV3, private val modelDir: File) {
        fun engine(threads: Int, protectedRanges: (String) -> List<IntRange>): T5Engine {
            val entry = entry(manifest.model.file)
            val model = mapped(entry)?.let { buffer ->
                runCatching { T5ModelFiles.deleteCopies(modelDir) }
                T5Engine.Model.Buffer(buffer)
            } ?: try {
                T5Engine.Model.File(T5ModelFiles.extract(modelDir, entry) { assets.open(ASSET_DIR + entry.path) }.path)
            } catch (e: IOException) {
                // No room for the copy: build the session from memory instead (needs largeHeap on Android).
                Log.w(TAG, "model copy failed, reading it into memory: ${e.message}")
                T5Engine.Model.Buffer(T5ModelFiles.readDirect(entry) { assets.open(ASSET_DIR + entry.path) })
            }
            return T5Engine.create(manifest, model, ::read, threads, protectedRanges)
        }

        /**
         * model.onnx mapped straight from the APK when the build stores it uncompressed (no copy on storage or heap);
         * null for a compressed asset, which cannot be opened as a file descriptor.
         */
        private fun mapped(entry: MtPackageManifest.FileEntry): ByteBuffer? = try {
            assets.openFd(ASSET_DIR + entry.path).use { afd ->
                if (afd.length != entry.bytes) {
                    null
                } else {
                    afd.createInputStream().channel.use { it.map(FileChannel.MapMode.READ_ONLY, afd.startOffset, afd.length) }
                }
            }
        } catch (e: IOException) {
            null
        }

        private fun entry(path: String): MtPackageManifest.FileEntry =
            manifest.files.firstOrNull { it.path == path } ?: throw IOException("$path không có trong manifest")

        /** Reads a small package file (tokenizer) into an array of the size the manifest declares (no growth copies). */
        private fun read(path: String): ByteArray {
            val out = ByteArray(Math.toIntExact(entry(path).bytes))
            assets.open(ASSET_DIR + path).use { input ->
                var off = 0
                while (off < out.size) {
                    val n = input.read(out, off, out.size - off)
                    if (n < 0) throw IOException("$path ngắn hơn manifest ($off/${out.size} B)")
                    off += n
                }
                if (input.read() != -1) throw IOException("$path dài hơn manifest")
            }
            return out
        }
    }

    companion object {
        /** How long a model nobody wants after a partial [release] stays loaded (a direction swap prepares at once). */
        const val KEEP_AFTER_PARTIAL_RELEASE_MS = 3_000L

        private const val ASSET_DIR = "mt/"
        private const val TAG = "T5Translator"
    }
}
