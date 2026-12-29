package vn.viettechtrans.app.ui.translate

import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.IntrinsicSize
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.res.painterResource
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.withStyle
import androidx.compose.ui.unit.dp
import vn.viettechtrans.app.R
import vn.viettechtrans.app.mt.glossary.Doubt
import vn.viettechtrans.app.mt.glossary.GlossaryEntry
import vn.viettechtrans.app.mt.glossary.TermsFound
import vn.viettechtrans.app.mt.glossary.fromApp
import vn.viettechtrans.app.ui.common.cardColor
import vn.viettechtrans.app.ui.theme.LocalGradients

/**
 * "Thuật ngữ trong bản dịch": Core glossary entries found in the translation (docs/contracts/mt_package_v3.md §7),
 * each as term → its translation with the Vietnamese definition, then a note that the list may not fit the
 * context (and is temporary while the bundle is not complete). It sits under the result card, in the screen's
 * card style, with the brand gradient as the accent; it never changes the translation above it.
 *
 * DR-12: the entries marked in the translation come first, with a hint that tapping a marked word opens its note;
 * entries found but not marked ([TermsFound.doubtful]) follow under their own heading, each with the reason.
 * DR-13: an entry of the app's own notes says so, since the note at the bottom names Core's glossary.
 */
@Composable
internal fun TermsCard(terms: TermsFound, modifier: Modifier = Modifier) {
    Surface(modifier = modifier.fillMaxWidth(), shape = MaterialTheme.shapes.large, color = cardColor(), shadowElevation = 2.dp) {
        Column(modifier = Modifier.padding(20.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(
                stringResource(R.string.glossary_title),
                style = MaterialTheme.typography.labelLarge,
                color = MaterialTheme.colorScheme.onSurfaceVariant,
                modifier = Modifier.semantics { heading() },
            )
            if (terms.entries.isNotEmpty()) {
                Text(stringResource(R.string.glossary_hint), style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            for (entry in terms.entries) TermRow(entry)
            if (terms.more > 0) {
                Text(
                    stringResource(R.string.glossary_more, terms.more),
                    style = MaterialTheme.typography.bodySmall,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
            if (terms.doubtful.isNotEmpty()) {
                Text(
                    stringResource(R.string.glossary_doubtful_title),
                    style = MaterialTheme.typography.labelLarge,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 4.dp).semantics { heading() },
                )
                for (d in terms.doubtful) TermRow(d.entry, reason = stringResource(doubtText(d.doubt)))
            }
            Row(verticalAlignment = Alignment.Top) {
                Icon(
                    painterResource(R.drawable.ic_info),
                    contentDescription = null,
                    tint = MaterialTheme.colorScheme.onSurfaceVariant,
                    modifier = Modifier.padding(top = 1.dp).size(16.dp),
                )
                Spacer(Modifier.width(8.dp))
                Text(
                    stringResource(
                        if (terms.complete) R.string.glossary_note else R.string.glossary_note_temporary,
                        terms.glossaryLabel,
                    ),
                    style = MaterialTheme.typography.labelMedium,
                    color = MaterialTheme.colorScheme.onSurfaceVariant,
                )
            }
        }
    }
}

/** Why a found entry is not marked in the translation (DR-12 §7.3). */
internal fun doubtText(doubt: Doubt): Int = when (doubt) {
    Doubt.CORE_CAVEAT -> R.string.glossary_doubt_core
    Doubt.NON_IT_SENSE -> R.string.glossary_doubt_non_it
    Doubt.SYLLABLE -> R.string.glossary_doubt_syllable
}

/** One entry; TalkBack reads it as one sentence instead of the arrow and the separate lines. [reason]: why it is not marked. */
@Composable
private fun TermRow(entry: GlossaryEntry, reason: String? = null) {
    // The same word in both languages ("token"): no arrow, and not read as "token, dịch là token" (as in TermNote).
    val translated = !entry.translation.equals(entry.term, ignoreCase = true)
    val spoken = (if (translated) stringResource(R.string.glossary_item, entry.term, entry.translation, entry.definitionVi) else "${entry.term}. ${entry.definitionVi}") +
        (reason?.let { " $it" } ?: "")
    Row(
        modifier = Modifier
            .fillMaxWidth()
            .height(IntrinsicSize.Min)
            .clearAndSetSemantics { contentDescription = spoken },
    ) {
        Box(
            modifier = Modifier
                .width(3.dp)
                .fillMaxHeight()
                .clip(CircleShape)
                .background(LocalGradients.current.brand),
        )
        Spacer(Modifier.width(12.dp))
        Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
            Text(
                buildAnnotatedString {
                    withStyle(SpanStyle(fontWeight = FontWeight.SemiBold, color = MaterialTheme.colorScheme.primary)) { append(entry.term) }
                    if (translated) append("  →  " + entry.translation)
                },
                style = MaterialTheme.typography.bodyLarge,
            )
            if (entry.definitionVi.isNotBlank()) {
                Text(entry.definitionVi, style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            if (entry.fromApp) {
                Text(stringResource(R.string.glossary_app_note), style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
            }
            reason?.let { Text("⚠ $it", style = MaterialTheme.typography.labelMedium, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        }
    }
}
