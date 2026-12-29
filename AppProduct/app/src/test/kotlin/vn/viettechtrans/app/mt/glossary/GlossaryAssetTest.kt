package vn.viettechtrans.app.mt.glossary

import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.annotation.Config
import org.robolectric.annotation.ConscryptMode
import vn.viettechtrans.app.VttApplication

/**
 * AppContainer's glossary: the packaged assets/mt/glossary.json when the MT package (v3) has one, which must then be
 * Core's v50/r02 bundle; null, without an error, when it is absent (v2 package or none). Runs on the assets of this
 * checkout (not in git), so it checks whichever case is there. Conscrypt is off as in AppSmokeTest.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [35])
@ConscryptMode(ConscryptMode.Mode.OFF)
class GlossaryAssetTest {
    @Test
    fun packagedGlossaryIsCoresBundleOrAbsent() = runBlocking {
        val app = ApplicationProvider.getApplicationContext<VttApplication>()
        val packaged = runCatching { app.assets.open(Glossary.ASSET).close() }.isSuccess
        val glossary = app.container.glossary()
        if (packaged) {
            assertNotNull("assets/${Glossary.ASSET} is present but did not load", glossary)
            assertEquals("v50/r02", glossary!!.label)
            assertEquals(3105, glossary.entries.size)
            assertEquals(false, glossary.complete)
        } else {
            assertNull(glossary)
        }
        // Loaded once: the second call returns the same result without reading the asset again.
        assertEquals(glossary, app.container.glossary())
    }

    /**
     * DR-12: the packaged bundle passes the manifest check (SHA-256 5e08fe3f…, v50/r02), and the entries the display
     * policy names (Core caveats, transport-sense words) exist in it with that exact spelling, so the policy is not
     * silently empty. The transport-sense entries must still carry that sense: if a new bundle gives them an IT
     * meaning, the rule is revisited instead of hiding a correct note.
     */
    @Test
    fun packagedGlossaryMatchesTheManifestAndHoldsTheCoreCaveats() = runBlocking {
        val app = ApplicationProvider.getApplicationContext<VttApplication>()
        val status = app.container.glossaryStatus()
        if (status !is GlossaryStatus.Ready) {
            assertNull("assets/${Glossary.ASSET} is present but unavailable: $status", runCatching { app.assets.open(Glossary.ASSET).close() }.getOrNull())
            return@runBlocking
        }
        assertEquals("5e08fe3fefe665d7732d91197ecaffad11166a0108650f562c4370d1540af472", status.sha256)
        val keys = status.glossary.entries.map { it.language to it.term }.toSet()
        for (caveat in TermDisplay.CORE_CAVEATS) assertTrue("$caveat not in the bundle", caveat in keys)
        val transport = status.glossary.entries.filter { (it.language to it.term) in TermDisplay.NON_IT_SENSES }
            .associate { it.term to (it.translation to it.definitionEn) }
        assertEquals(
            mapOf(
                "platform" to ("sân ga" to "Station area where passengers board trains"),
                "transfer" to ("chuyển tuyến" to "Change from one transit service to another"),
            ),
            transport,
        )
        val syllables = status.glossary.entries.filter { TermDisplay.doubtOf(it) == Doubt.SYLLABLE }.map { it.term }.sorted()
        assertNotNull("assets/${AppTerms.ASSET} did not load", status.lookup.notes)
        assertEquals(listOf("dấu", "email", "ga", "ghim", "ghế", "lịch", "micro", "mã", "mục", "phường", "quận"), syllables)
    }
}
