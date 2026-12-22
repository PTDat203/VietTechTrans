package vn.viettechtrans.app.ui.common

import android.util.Log
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.widthIn
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.LinkAnnotation
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.TextLayoutResult
import androidx.compose.ui.text.TextLinkStyles
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextDecoration
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.IntRect
import androidx.compose.ui.unit.IntSize
import androidx.compose.ui.unit.LayoutDirection
import androidx.compose.ui.unit.dp
import androidx.compose.ui.window.Popup
import androidx.compose.ui.window.PopupPositionProvider
import androidx.compose.ui.window.PopupProperties
import kotlin.math.roundToInt
import vn.viettechtrans.app.R
import vn.viettechtrans.app.mt.glossary.Glossary
import vn.viettechtrans.app.mt.glossary.GlossaryTrace
import vn.viettechtrans.app.mt.glossary.TermMark

/**
 * What a translation needs to mark its glossary terms (DR-12); [glossary] null: nothing is marked. [request] and
 * [sha256] (of the glossary file) go into the trace line written when a note is opened ([GlossaryTrace.shown]).
 */
data class TermNotes(
    val glossary: Glossary? = null,
    val marks: List<TermMark> = emptyList(),
    val request: String = "",
    val sha256: String = "",
)

/**
 * A translation with its Core glossary terms marked (DR-12): each marked term ([TermMark.marked]) is underlined on a
 * light background and is a link; tapping it opens a note next to the term with the term's translation and both
 * definitions from the glossary. The text itself is never changed: copy, share, speech and history use the plain
 * translation. Unmarked (doubtful) matches look like the rest of the text.
 */
@Composable
fun TermMarkedText(
    text: String,
    notes: TermNotes,
    style: TextStyle,
    color: Color,
    markBackground: Color,
    modifier: Modifier = Modifier,
    fontWeight: FontWeight? = null,
) {
    val glossary = notes.glossary
    val marked = if (glossary == null) emptyList() else notes.marks.filter { it.marked && it.end <= text.length }
    var open by remember(text, notes) { mutableStateOf<TermMark?>(null) }
    var layout by remember { mutableStateOf<TextLayoutResult?>(null) }
    val linkStyles = TextLinkStyles(
        style = SpanStyle(background = markBackground, textDecoration = TextDecoration.Underline),
        pressedStyle = SpanStyle(background = markBackground.copy(alpha = minOf(1f, markBackground.alpha * 2f)), textDecoration = TextDecoration.Underline),
    )
    // Keyed on notes as well: each link writes to the `open` state of its own lookup, so the links are rebuilt whenever
    // that state is (a new lookup of the same text, e.g. Dịch pressed again, must still open notes).
    val annotated = remember(text, marked, linkStyles, notes) {
        buildAnnotatedString {
            append(text)
            for (m in marked) {
                addLink(LinkAnnotation.Clickable(tag = "term:${m.start}", styles = linkStyles) { open = m }, m.start, m.end)
            }
        }
    }
    Box(modifier) {
        Text(annotated, style = style, color = color, fontWeight = fontWeight, onTextLayout = { layout = it })
        val m = open
        val l = layout
        if (m != null && l != null && glossary != null) {
            LaunchedEffect(m) {
                if (Log.isLoggable(GlossaryTrace.TAG, Log.DEBUG)) Log.d(GlossaryTrace.TAG, GlossaryTrace.shown(glossary, notes.sha256, notes.request, m, text))
            }
            TermNotePopup(m, text, glossary, spanBounds(l, m), onDismiss = { open = null })
        }
    }
}

/** The box around the term (its first line when it wraps), in the text's own coordinates. */
private fun spanBounds(l: TextLayoutResult, m: TermMark): IntRect {
    val first = l.getBoundingBox(m.start)
    val lastIndex = (m.end - 1).coerceAtLeast(m.start)
    val last = l.getBoundingBox(lastIndex)
    val sameLine = l.getLineForOffset(m.start) == l.getLineForOffset(lastIndex)
    val right = if (sameLine) last.right else l.getLineRight(l.getLineForOffset(m.start))
    return IntRect(first.left.roundToInt(), first.top.roundToInt(), right.roundToInt(), first.bottom.roundToInt())
}

/** Below the term when there is room in the window, otherwise above it; centred on it and kept inside the window. */
private class TermPopupPosition(private val span: IntRect, private val gap: Int) : PopupPositionProvider {
    override fun calculatePosition(anchorBounds: IntRect, windowSize: IntSize, layoutDirection: LayoutDirection, popupContentSize: IntSize): IntOffset {
        val centre = anchorBounds.left + (span.left + span.right) / 2
        val x = (centre - popupContentSize.width / 2).coerceIn(0, maxOf(0, windowSize.width - popupContentSize.width))
        val below = anchorBounds.top + span.bottom + gap
        val y = if (below + popupContentSize.height <= windowSize.height) below else (anchorBounds.top + span.top - gap - popupContentSize.height).coerceAtLeast(0)
        return IntOffset(x, y)
    }
}

@Composable
private fun TermNotePopup(m: TermMark, text: String, glossary: Glossary, span: IntRect, onDismiss: () -> Unit) {
    val gap = with(LocalDensity.current) { 6.dp.roundToPx() }
    Popup(popupPositionProvider = remember(span, gap) { TermPopupPosition(span, gap) }, onDismissRequest = onDismiss, properties = PopupProperties(focusable = true)) {
        TermNote(m, text.substring(m.start, m.end), glossary, onDismiss)
    }
}

/**
 * The note of one term: the term as written in the translation → its translation in the glossary, the Vietnamese and
 * English definitions, and where the information comes from. Core asks to call it IT information from the glossary,
 * not the only meaning in the sentence (GLOSSARY.md phase 2–4).
 */
@Composable
internal fun TermNote(m: TermMark, written: String, glossary: Glossary, onDismiss: () -> Unit) {
    val e = m.entry
    val source = stringResource(if (glossary.complete) R.string.term_note_source else R.string.term_note_source_temporary, glossary.label)
    val spoken = stringResource(R.string.glossary_item, written, e.translation, e.definitionVi)
    Surface(
        modifier = Modifier.padding(horizontal = 12.dp).widthIn(max = 340.dp),
        shape = MaterialTheme.shapes.large,
        color = MaterialTheme.colorScheme.surfaceContainerHigh,
        shadowElevation = 8.dp,
        tonalElevation = 2.dp,
    ) {
        Column(modifier = Modifier.padding(start = 16.dp, end = 8.dp, top = 14.dp, bottom = 4.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Column(modifier = Modifier.padding(end = 8.dp).semantics(mergeDescendants = true) { contentDescription = spoken }, verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text(
                    buildAnnotatedString {
                        pushStyle(SpanStyle(fontWeight = FontWeight.SemiBold))
                        append(written)
                        pop()
                        append("  →  ")
                        pushStyle(SpanStyle(fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.primary))
                        append(e.translation)
                        pop()
                    },
                    style = MaterialTheme.typography.titleMedium,
                )
                if (e.definitionVi.isNotBlank()) Text(e.definitionVi, style = MaterialTheme.typography.bodyMedium)
                if (e.definitionEn.isNotBlank()) {
                    Text(e.definitionEn, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
                }
            }
            HorizontalDivider(modifier = Modifier.padding(top = 2.dp, end = 8.dp))
            Text(source, style = MaterialTheme.typography.labelSmall, color = MaterialTheme.colorScheme.onSurfaceVariant, modifier = Modifier.padding(end = 8.dp))
            TextButton(onClick = onDismiss, modifier = Modifier.align(Alignment.End)) { Text(stringResource(R.string.term_note_close)) }
        }
    }
}
