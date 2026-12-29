package vn.viettechtrans.app.ui.translate

import android.content.Context
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.hasText
import androidx.compose.ui.test.isHeading
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performScrollTo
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
import vn.viettechtrans.app.mt.glossary.Doubt
import vn.viettechtrans.app.mt.glossary.DoubtfulTerm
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

    /** DR-12: the hint about tapping marked words, then the entries found but not marked, each with its reason. */
    @Test
    fun listsDoubtfulEntriesUnderTheirOwnHeading() {
        val folder = GlossaryEntry("vi", "mục", "category", "Category for requests", "phân loại dùng cho yêu cầu")
        val file = GlossaryEntry("vi", "tệp", "attachment", "File sent with a message", "tệp gửi cùng tin nhắn")
        val platform = GlossaryEntry("en", "platform", "sân ga", "Station area where passengers board trains", "Khu vực hành khách lên tàu")
        var terms by mutableStateOf(
            TermsFound(
                listOf(dashboard), more = 0, glossaryLabel = "v50/r02", complete = false,
                doubtful = listOf(
                    DoubtfulTerm(folder, Doubt.SYLLABLE), DoubtfulTerm(file, Doubt.CORE_CAVEAT), DoubtfulTerm(platform, Doubt.NON_IT_SENSE),
                ),
            ),
        )
        // Scrollable like the Dịch nhanh screen: three doubtful rows are taller than Robolectric's default screen.
        compose.setContent { VttTheme { Column(Modifier.verticalScroll(rememberScrollState())) { TermsCard(terms) } } }
        compose.onNodeWithText(str(R.string.glossary_hint)).assertIsDisplayed()
        compose.onNode(hasText(str(R.string.glossary_doubtful_title)) and isHeading()).performScrollTo().assertIsDisplayed()
        val reasons = listOf(folder to R.string.glossary_doubt_syllable, file to R.string.glossary_doubt_core, platform to R.string.glossary_doubt_non_it)
        for ((e, reason) in reasons) {
            compose.onNodeWithContentDescription(str(R.string.glossary_item, e.term, e.translation, e.definitionVi) + " " + str(reason))
                .performScrollTo().assertIsDisplayed()
        }
        // Nothing marked: no hint about marked words, the doubtful list still shows.
        terms = TermsFound(emptyList(), 0, "v50/r02", false, listOf(DoubtfulTerm(folder, Doubt.SYLLABLE)))
        compose.waitForIdle()
        compose.onAllNodesWithText(str(R.string.glossary_hint)).assertCountEquals(0)
        compose.onNode(hasText(str(R.string.glossary_doubtful_title)) and isHeading()).assertIsDisplayed()
    }

    /** The same word in both languages is read once, not "token, dịch là token"; other entries still name the translation. */
    @Test
    fun aWordKeptInBothLanguagesIsNotReadAsItsOwnTranslation() {
        val token = GlossaryEntry("en", "token", "token", "credential representing granted access", "mã đại diện cho quyền truy cập")
        show(TermsFound(listOf(token, dashboard), more = 0, glossaryLabel = "v50/r02", complete = false))
        compose.onNodeWithContentDescription("token. mã đại diện cho quyền truy cập").assertIsDisplayed()
        compose.onNodeWithContentDescription(str(R.string.glossary_item, "dashboard", "bảng điều khiển", dashboard.definitionVi)).assertIsDisplayed()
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
