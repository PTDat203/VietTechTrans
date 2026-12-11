package vn.viettechtrans.app.mt.glossary

import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import kotlinx.coroutines.runBlocking
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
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
}
