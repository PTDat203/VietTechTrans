package vn.viettechtrans.app.ui.common

import android.content.Context
import android.content.pm.ActivityInfo
import androidx.activity.ComponentActivity
import androidx.compose.foundation.clickable
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.SemanticsActions
import androidx.compose.ui.test.assertCountEquals
import androidx.compose.ui.test.assertIsDisplayed
import androidx.compose.ui.test.click
import androidx.compose.ui.test.junit4.v2.createComposeRule
import androidx.compose.ui.test.onAllNodesWithText
import androidx.compose.ui.test.onNodeWithContentDescription
import androidx.compose.ui.test.onNodeWithText
import androidx.compose.ui.test.performClick
import androidx.compose.ui.test.performTouchInput
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.unit.sp
import androidx.test.core.app.ApplicationProvider
import androidx.test.ext.junit.runners.AndroidJUnit4
import org.junit.Assert.assertEquals
import org.junit.Rule
import org.junit.Test
import org.junit.rules.ExternalResource
import org.junit.rules.RuleChain
import org.junit.runner.RunWith
import org.robolectric.Shadows.shadowOf
import org.robolectric.annotation.Config
import org.robolectric.annotation.ConscryptMode
import org.robolectric.annotation.GraphicsMode
import vn.viettechtrans.app.R
import vn.viettechtrans.app.mt.Lang
import vn.viettechtrans.app.mt.glossary.AppTerms
import vn.viettechtrans.app.mt.glossary.Glossary
import vn.viettechtrans.app.mt.glossary.GlossaryEntry
import vn.viettechtrans.app.mt.glossary.TermMark
import vn.viettechtrans.app.mt.glossary.marks
import vn.viettechtrans.app.ui.theme.VttTheme

/**
 * DR-12 on the JVM (Robolectric): a marked term is a link that opens its note (term as written → translation, both
 * definitions, where it comes from) without triggering the bubble's own tap; a tap elsewhere, on an unmarked
 * (doubtful) match or with marking off still reaches the bubble; the text itself is never changed. Conscrypt is off
 * as in AppSmokeTest; native graphics so the text is measured and a tap lands on the character it aims at.
 */
@RunWith(AndroidJUnit4::class)
@Config(sdk = [35])
@ConscryptMode(ConscryptMode.Mode.OFF)
@GraphicsMode(GraphicsMode.Mode.NATIVE)
class TermMarkedTextTest {
    private val context: Context get() = ApplicationProvider.getApplicationContext()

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

    private val router = GlossaryEntry("vi", "bộ định tuyến", "router", "Device that forwards packets between networks", "Thiết bị chuyển gói tin giữa các mạng")
    private val folder = GlossaryEntry("vi", "mục", "category", "Category for requests", "phân loại dùng cho yêu cầu")
    private val g = Glossary.of(listOf(router, folder), version = 50, revision = "r02")

    private val text = "Vui lòng khởi động lại bộ định tuyến rồi mở thư mục."

    private var bubbleTaps by mutableIntStateOf(0)

    private fun show(notes: TermNotes) = compose.setContent {
        VttTheme {
            TermMarkedText(
                text, notes, style = TextStyle(fontSize = 20.sp), color = Color.Black, markBackground = Color.Yellow,
                modifier = Modifier.clickable { bubbleTaps++ },
            )
        }
    }

    /** Taps the character at [offset] of the translation, where the text layout put it. */
    private fun tapAt(offset: Int) {
        val node = compose.onNodeWithText(text, useUnmergedTree = true)
        val layouts = mutableListOf<TextLayoutResult>()
        node.fetchSemanticsNode().config[SemanticsActions.GetTextLayoutResult].action!!.invoke(layouts)
        val box = layouts.first().getBoundingBox(offset)
        node.performTouchInput { click(box.center) }
        compose.waitForIdle()
    }

    @Test
    fun tappingAMarkedTermOpensItsNote() {
        show(TermNotes(g, g.marks(text, Lang.VI)))
        tapAt(text.indexOf("định tuyến"))
        val spoken = str(R.string.glossary_item, "bộ định tuyến", "router", router.definitionVi)
        compose.onNodeWithContentDescription(spoken).assertIsDisplayed()
        compose.onNodeWithText(router.definitionEn).assertIsDisplayed()
        compose.onNodeWithText(str(R.string.term_note_source_temporary, "v50/r02")).assertIsDisplayed()
        assertEquals("the term's own tap must not open the bubble's full screen", 0, bubbleTaps)
        compose.onNodeWithText(str(R.string.term_note_close)).performClick()
        compose.onAllNodesWithText(router.definitionEn).assertCountEquals(0)
        // The translation is shown as it is.
        compose.onNodeWithText(text, useUnmergedTree = true).assertIsDisplayed()
    }

    /** DR-13: an app note shows the longer explanation, names the app as its source, and needs no "token → token". */
    @Test
    fun anAppNoteShowsItsExplanationAndSource() {
        val token = GlossaryEntry("vi", "bộ định tuyến", "Bộ định tuyến", "def en", "định nghĩa", listOf(AppTerms.GROUP, "x"))
        val at = text.indexOf("bộ định tuyến")
        show(TermNotes(g, listOf(TermMark(at, at + token.term.length, token, doubt = null, detail = "Giải thích dài."))))
        tapAt(at + 2)
        compose.onNodeWithContentDescription("bộ định tuyến. định nghĩa. Giải thích dài.").assertIsDisplayed()
        compose.onNodeWithText("Giải thích dài.").assertIsDisplayed()
        compose.onNodeWithText(str(R.string.term_note_source_app)).assertIsDisplayed()
        compose.onAllNodesWithText("→", substring = true).assertCountEquals(0)
    }

    @Test
    fun otherTapsStillReachTheBubble() {
        show(TermNotes(g, g.marks(text, Lang.VI)))
        tapAt(1) // "Vui"
        assertEquals(1, bubbleTaps)
        // "mục" inside "thư mục" is found but not marked (one-syllable entry): no link, no note.
        tapAt(text.indexOf("mục") + 1)
        assertEquals(2, bubbleTaps)
        compose.onAllNodesWithText(folder.definitionEn).assertCountEquals(0)
    }

    @Test
    fun withoutAGlossaryNothingIsMarked() {
        show(TermNotes(glossary = null, marks = g.marks(text, Lang.VI)))
        tapAt(text.indexOf("định tuyến"))
        assertEquals(1, bubbleTaps)
        compose.onAllNodesWithText(router.definitionEn).assertCountEquals(0)
    }

    /** Dịch nhanh keeps the translation selectable for copying: a tap on a term still opens its note there. */
    @Test
    fun aTermInsideASelectableTranslationStillOpensItsNote() {
        compose.setContent {
            VttTheme {
                SelectionContainer {
                    TermMarkedText(text, TermNotes(g, g.marks(text, Lang.VI)), style = TextStyle(fontSize = 20.sp), color = Color.Black, markBackground = Color.Yellow)
                }
            }
        }
        tapAt(text.indexOf("định tuyến"))
        compose.onNodeWithText(router.definitionEn).assertIsDisplayed()
    }

    /**
     * The open note belongs to one translation and one lookup: a new one of either closes it (same glossary), and the
     * terms of the new lookup still open notes (Dịch pressed again on the same sentence gives the same text).
     */
    @Test
    fun aNewTranslationOrLookupClosesTheOpenNote() {
        var shown by mutableStateOf(text to TermNotes(g, g.marks(text, Lang.VI), request = "dich#1"))
        compose.setContent {
            VttTheme { TermMarkedText(shown.first, shown.second, style = TextStyle(fontSize = 20.sp), color = Color.Black, markBackground = Color.Yellow) }
        }
        tapAt(text.indexOf("định tuyến"))
        compose.onNodeWithText(router.definitionEn).assertIsDisplayed()
        // A new translation that also holds the term: its own mark, no note open.
        val next = "Bộ định tuyến đã khởi động lại."
        shown = next to TermNotes(g, g.marks(next, Lang.VI), request = "dich#2")
        compose.waitForIdle()
        compose.onAllNodesWithText(router.definitionEn).assertCountEquals(0)
        compose.onNodeWithText(next, useUnmergedTree = true).assertIsDisplayed()
        // Same text, a new lookup (for example the glossary was reloaded): the note closes too.
        shown = text to TermNotes(g, g.marks(text, Lang.VI), request = "dich#3")
        compose.waitForIdle()
        tapAt(text.indexOf("định tuyến"))
        compose.onNodeWithText(router.definitionEn).assertIsDisplayed()
        shown = text to TermNotes(g, g.marks(text, Lang.VI), request = "dich#4")
        compose.waitForIdle()
        compose.onAllNodesWithText(router.definitionEn).assertCountEquals(0)
        tapAt(text.indexOf("định tuyến"))
        compose.onNodeWithText(router.definitionEn).assertIsDisplayed()
    }
}
