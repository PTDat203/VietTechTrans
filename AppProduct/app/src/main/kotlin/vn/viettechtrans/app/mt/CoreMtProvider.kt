package vn.viettechtrans.app.mt

import android.content.Context
import android.content.res.AssetManager
import java.io.File
import java.io.FileNotFoundException
import java.io.IOException
import java.security.MessageDigest
import vn.viettechtrans.app.mt.marian.MarianTranslator
import vn.viettechtrans.app.mt.t5.T5Translator

/** Result of looking for the MT package in `assets/mt/`. */
sealed interface CoreMt {
    /** No `assets/mt/manifest.json` (tools/mt/package_mt.py not run): the app shows the source text only. */
    data object NotInstalled : CoreMt

    data class Invalid(val reasons: List<String>) : CoreMt

    /**
     * [manifest]: [MtPackageManifestV3] (schema 3, Student v2 T5) or [MtPackageManifest] (schema 2, Student v1 MarianMT).
     * [manifestSha256]: SHA-256 of the manifest bytes, written into rule logs and evidence (policy §8).
     */
    data class Available(val translator: Translator, val manifest: MtPackage, val manifestSha256: String = "") : CoreMt
}

/** Entry point for the Main-Core MT package (Student v2 since Core 9th, packaged in Phase 04). */
object CoreMtProvider {
    /** Intra-op threads of the app's own translator (the audio pipeline keeps the other cores). */
    const val DEFAULT_THREADS = 2

    /**
     * Reads and checks `assets/mt/manifest.json`; its schema major picks the engine: 3 -> [T5Translator]
     * (docs/contracts/mt_package_v3.md), 2 -> [MarianTranslator] (mt_package_v2.md), anything else is [CoreMt.Invalid].
     * [protectedRanges]: literal ranges the R09 segmentation must not split.
     */
    fun open(context: Context, protectedRanges: (String) -> List<IntRange> = { emptyList() }): CoreMt {
        val assets = context.applicationContext.assets
        val bytes = try {
            assets.open(MtPackageManifest.ASSET_PATH).use { it.readBytes() }
        } catch (e: FileNotFoundException) {
            return CoreMt.NotInstalled
        } catch (e: IOException) {
            return CoreMt.Invalid(listOf("Không đọc được ${MtPackageManifest.ASSET_PATH}: ${e.message}"))
        }
        val (manifest, problems) = parse(bytes.decodeToString()) { path -> exists(assets, "mt/$path") }
        if (manifest == null || problems.isNotEmpty()) return CoreMt.Invalid(problems)
        val sha = MessageDigest.getInstance("SHA-256").digest(bytes).joinToString("") { "%02x".format(it) }
        return CoreMt.Available(translator(context, manifest, DEFAULT_THREADS, protectedRanges), manifest, sha)
    }

    /**
     * The manifest [text] parsed by the parser of its schema major and validated: (package, []) when usable, otherwise
     * the problems in Vietnamese. [exists] tells whether `assets/mt/<path>` is in the APK.
     */
    internal fun parse(text: String, exists: (String) -> Boolean): Pair<MtPackage?, List<String>> = try {
        when (val major = MtPackage.schemaMajor(text)) {
            MtPackageV3Validator.SUPPORTED_MAJOR -> MtPackageManifestV3.parse(text).let { it to MtPackageV3Validator.validate(it, exists) }
            MtPackageValidator.SUPPORTED_MAJOR -> MtPackageManifest.parse(text).let { it to MtPackageValidator.validate(it, exists) }
            null -> null to listOf("manifest.json sai định dạng: thiếu schema_version dạng <major>.<minor>")
            else -> null to listOf(
                "schema_version major $major: app chỉ nhận ${MtPackageV3Validator.SUPPORTED_MAJOR} (T5) hoặc ${MtPackageValidator.SUPPORTED_MAJOR} (MarianMT)",
            )
        }
    } catch (e: IllegalArgumentException) { // includes SerializationException
        null to listOf("manifest.json sai định dạng: ${e.message}")
    }

    /**
     * A new translator over [manifest] (a validated package, e.g. [CoreMt.Available.manifest]) with [threads] intra-op
     * threads, such as DeviceCheck's 4-thread run next to the app's own translator. The caller closes it.
     */
    fun translator(
        context: Context,
        manifest: MtPackage,
        threads: Int,
        protectedRanges: (String) -> List<IntRange> = { emptyList() },
    ): Translator {
        val assets = context.applicationContext.assets
        return when (manifest) {
            is MtPackageManifestV3 -> T5Translator(assets, manifest, modelDir(context), threads, protectedRanges)
            is MtPackageManifest -> MarianTranslator(assets, manifest, threads, protectedRanges)
            else -> throw IllegalArgumentException("Gói MT không hỗ trợ: ${manifest.javaClass.simpleName}")
        }
    }

    /** Copies of the v3 model out of the APK (t5.T5ModelFiles): not backed up, rebuilt from the APK when missing. */
    private fun modelDir(context: Context): File = File(context.applicationContext.noBackupFilesDir, "mt")

    private fun exists(assets: AssetManager, path: String): Boolean = try {
        assets.open(path).close()
        true
    } catch (e: IOException) {
        false
    }
}
