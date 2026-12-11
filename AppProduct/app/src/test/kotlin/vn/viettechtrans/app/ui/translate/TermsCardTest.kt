package vn.viettechtrans.app.ui.translate

import android.content.Context
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isHeading
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Rule
import org.junit.Test
import org.junit.rules.ExternalResource
import org.junit.rules.RuleChain
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.ConscryptMode
import vn.viettechtrans.app.R
import vn.viettechtrans.app.mt.glossary.GlossaryEntry
import vn.viettechtrans.app.mt.glossary.TermsFound
import vn.viettechtrans.app.ui.theme.VttTheme

/**
 * "Thuật ngữ trong bản dịch" (JVM, Robolectric): title as a heading, one spoken sentence per entry (term, its
 * translation, Vietnamese definition) instead of the arrow, the count of entries not shown, and the note that
 * names the glossary version and says it may not fit the context (temporary while Core's review is incomplete).
 * Conscrypt is off for the same reason as in AppSmokeTest.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [35])
@ConscryptMode(ConscryptMode.Mode.OFF)
class TermsCardTest {
    private val context: Context get() = ApplicationProvider.getApplicationContext()

    /** createComposeRule hosts the content in a ComponentActivity, which the app manifest does not declare. */
    private val declareHost = object : ExternalResource() {
        override fun before() {
            val info = ActivityInfo().apply {
                name = ComponentActivity::class.java.name
                packageName = context.packageName
            }
            shadowOf(context.packageManager).addOrUpdateActivity(info)
        }
    }

    private val compose = createComposeRule()

    @get:Rule
    val rules: RuleChain = RuleChain.outerRule(declareHost).around(compose)

    private fun str(id: Int, vararg args: Any) = context.getString(id, *args)

    private val dashboard = GlossaryEntry("en", "dashboard", "bảng điều khiển", "Screen summarizing system information", "Màn hình tóm tắt trạng thái hệ thống")
    private val gateway = GlossaryEntry("en", "API gateway", "cổng API", "Single entry point for APIs", "Điểm vào chung cho các API")

    private fun show(terms: TermsFound) = compose.setContent { VttTheme { TermsCard(terms) } }

    @Test
    fun listsEachTermWithItsTranslationAndDefinition() {
        show(TermsFound(listOf(dashboard, gateway), more = 0, glossaryLabel = "v50/r02", complete = false))
        compose.onNode(hasText(str(R.string.glossary_title)) and isHeading()).assertIsDisplayed()
        for (e in listOf(dashboard, gateway)) {
            compose.onNodeWithContentDescription(str(R.string.glossary_item, e.term, e.translation, e.definitionVi)).assertIsDisplayed()
        }
        // The arrow line is drawn, not read: each entry is one sentence for TalkBack.
        compose.onAllNodesWithText("→", substring = true).assertCountEquals(0)
        compose.onNodeWithText(str(R.string.glossary_note_temporary, "v50/r02")).assertIsDisplayed()
        compose.onAllNodesWithText(str(R.string.glossary_more, 1).substringBefore("1"), substring = true).assertCountEquals(0)
    }

    @Test
    fun countsTheEntriesNotShown() {
        show(TermsFound(listOf(dashboard), more = 2, glossaryLabel = "v50/r02", complete = false))
        compose.onNodeWithText(str(R.string.glossary_more, 2)).assertIsDisplayed()
    }

    @Test
    fun completeGlossaryIsNotCalledTemporary() {
        show(TermsFound(listOf(dashboard), more = 0, glossaryLabel = "v51/r03", complete = true))
        compose.onNodeWithText(str(R.string.glossary_note, "v51/r03")).assertIsDisplayed()
        compose.onAllNodesWithText(str(R.string.glossary_note_temporary, "v51/r03")).assertCountEquals(0)
    }
}
