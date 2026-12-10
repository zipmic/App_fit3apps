package dev.fit3.toolkit

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.clickable
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.foundation.layout.*
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.graphics.StrokeCap
import androidx.compose.ui.semantics.clearAndSetSemantics
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.selection.toggleable
import androidx.compose.ui.semantics.Role
import androidx.compose.material3.*
import androidx.compose.runtime.Composable
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp

/** Buttons at least 48 dp high (the touch target Android's accessibility guidelines ask for) */
private val tall = Modifier.fillMaxWidth().heightIn(min = 52.dp)          // every action button is as wide as the column and the same height
@Composable fun PrimaryButton(onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) = Button(onClick, tall.then(modifier), enabled, content = content)
@Composable fun SecondaryButton(onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) = OutlinedButton(onClick, tall.then(modifier), enabled, content = content)
@Composable fun DangerButton(onClick: () -> Unit, modifier: Modifier = Modifier, enabled: Boolean = true, content: @Composable RowScope.() -> Unit) =
    Button(onClick, tall.then(modifier), enabled, colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error, contentColor = MaterialTheme.colorScheme.onError), content = content)

enum class Tone { Info, Good, Warn }

/** A card with a leading symbol: information, a success or a warning. The meaning is in the words and the symbol as well, never only in the colour. */
@Composable
fun Notice(tone: Tone, title: String, modifier: Modifier = Modifier, body: @Composable (ColumnScope.() -> Unit)? = null) {
    val c = MaterialTheme.colorScheme
    val (bg, fg, mark) = when (tone) { Tone.Info -> Triple(c.secondaryContainer, c.onSecondaryContainer, "i"); Tone.Good -> Triple(c.primaryContainer, c.onPrimaryContainer, "✔"); Tone.Warn -> Triple(c.errorContainer, c.onErrorContainer, "!") }
    Card(modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = bg, contentColor = fg)) {
        Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
            Box(Modifier.size(28.dp).border(2.dp, fg, CircleShape), contentAlignment = Alignment.Center) { Text(mark, style = MaterialTheme.typography.labelLarge) }
            Column(verticalArrangement = Arrangement.spacedBy(4.dp)) { Text(title, style = MaterialTheme.typography.titleSmall); body?.invoke(this) }
        }
    }
}

/** Numbered dots joined by a bar: where you are in the wizard (done, current, to do), with a spoken description for TalkBack */
@Composable
fun Stepper(names: List<String>, current: Int) {
    val c = MaterialTheme.colorScheme
    Column(Modifier.fillMaxWidth().semantics { contentDescription = "Step ${current + 1} of ${names.size}: ${names[current]}" }, verticalArrangement = Arrangement.spacedBy(8.dp)) {
        Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) {
            names.indices.forEach { i ->
                val done = i < current; val now = i == current
                Box(Modifier.size(28.dp).background(if (done || now) c.primary else c.surfaceVariant, CircleShape), contentAlignment = Alignment.Center) {
                    Text(if (done) "✔" else "${i + 1}", color = if (done || now) c.onPrimary else c.onSurfaceVariant, style = MaterialTheme.typography.labelLarge)
                }
                if (i < names.lastIndex) HorizontalDivider(Modifier.weight(1f), thickness = 3.dp, color = if (i < current) c.primary else c.surfaceVariant)
            }
        }
        Text(names[current], style = MaterialTheme.typography.headlineSmall)
    }
}

/** The running operation: what it is doing and how far it got */
@Composable
fun StatusCard(busy: Boolean, status: String, progress: Triple<String, Long, Long>?) {
    val failed = !busy && status.contains("failed")
    if (!busy && !failed) return                       // a finished operation is shown by the screen itself (a notice, the list); only work in progress and failures take room here
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = if (failed) MaterialTheme.colorScheme.errorContainer else MaterialTheme.colorScheme.surfaceVariant,
        contentColor = if (failed) MaterialTheme.colorScheme.onErrorContainer else MaterialTheme.colorScheme.onSurfaceVariant)) {
        Column(Modifier.padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Text(status, style = MaterialTheme.typography.bodyMedium)
            if (busy && (progress == null || progress.third <= 0)) LinearProgressIndicator(Modifier.fillMaxWidth())
            progress?.let { (l, d, t) -> if (busy && t > 0) { LinearProgressIndicator(progress = { d.toFloat() / t }, Modifier.fillMaxWidth()); Text("$l ${d * 100 / t} %  ($d / $t B)", style = MaterialTheme.typography.labelSmall) } }
        }
    }
}

/** A route through the watch's menus, e.g. Settings > General > Reset, as small chips joined by drawn chevrons (no text arrows). No segment ever breaks across lines. Read out as "Settings, then General, then Reset". */
@OptIn(ExperimentalLayoutApi::class)
@Composable
fun MenuPath(vararg parts: String) {
    val c = MaterialTheme.colorScheme
    FlowRow(Modifier.fillMaxWidth().clearAndSetSemantics { contentDescription = parts.joinToString(", then ") }, verticalArrangement = Arrangement.spacedBy(6.dp)) {
        parts.forEachIndexed { i, p ->
            if (i > 0) Canvas(Modifier.align(Alignment.CenterVertically).padding(horizontal = 2.dp).size(12.dp)) {
                val w = 1.8.dp.toPx(); drawLine(c.onSurfaceVariant, Offset(size.width * .3f, size.height * .15f), Offset(size.width * .75f, size.height * .5f), w, StrokeCap.Round)
                drawLine(c.onSurfaceVariant, Offset(size.width * .75f, size.height * .5f), Offset(size.width * .3f, size.height * .85f), w, StrokeCap.Round)
            }
            Surface(shape = MaterialTheme.shapes.small, color = c.surfaceVariant, contentColor = c.onSurfaceVariant) {
                Text(p, Modifier.padding(horizontal = 8.dp, vertical = 5.dp), style = MaterialTheme.typography.labelMedium, maxLines = 1, softWrap = false) }
        }
    }
}

/** a checkbox whose whole row is the touch target */
@Composable
fun CheckRow(checked: Boolean, onChange: (Boolean) -> Unit, content: @Composable ColumnScope.() -> Unit) {
    Row(Modifier.fillMaxWidth().heightIn(min = 48.dp).toggleable(checked, role = Role.Checkbox, onValueChange = onChange), verticalAlignment = Alignment.Top, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Checkbox(checked, null, Modifier.padding(top = 4.dp)); Column(Modifier.padding(top = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp), content = content)
    }
}

/** a list item with a drawn dot instead of a text bullet */
@Composable
fun Bullet(text: String, content: (@Composable ColumnScope.() -> Unit)? = null) {
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        Box(Modifier.padding(top = 9.dp).size(6.dp).background(MaterialTheme.colorScheme.primary, CircleShape))
        Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Text(text, style = MaterialTheme.typography.bodyMedium); content?.invoke(this) }
    }
}

/** a label with a switch, the whole row is the touch target */
@Composable
fun SwitchRow(title: String, checked: Boolean, onChange: (Boolean) -> Unit, caption: String? = null) {
    Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).padding(vertical = 6.dp).toggleable(checked, role = Role.Switch, onValueChange = onChange), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) {
        Column(Modifier.weight(1f), verticalArrangement = Arrangement.spacedBy(4.dp)) { Text(title, style = MaterialTheme.typography.titleSmall); if (caption != null) Text(caption, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        Switch(checked, null)
    }
}

/** A titled card whose body folds away: the Debug tab keeps its rarely used tools one tap from sight instead of one long scroll */
@Composable
fun Section(title: String, expanded: Boolean = false, content: @Composable ColumnScope.() -> Unit) {
    var open by rememberSaveable(title) { mutableStateOf(expanded) }; val c = MaterialTheme.colorScheme
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = c.surfaceContainer, contentColor = c.onSurface)) {
        Row(Modifier.fillMaxWidth().heightIn(min = 56.dp).clickable(role = Role.Button, onClickLabel = if (open) "Collapse" else "Expand") { open = !open }.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
            Canvas(Modifier.size(14.dp)) {
                val w = 2.dp.toPx(); val y0 = if (open) size.height * .7f else size.height * .3f; val y1 = if (open) size.height * .3f else size.height * .7f
                drawLine(c.onSurfaceVariant, Offset(size.width * .1f, y0), Offset(size.width * .5f, y1), w, StrokeCap.Round); drawLine(c.onSurfaceVariant, Offset(size.width * .5f, y1), Offset(size.width * .9f, y0), w, StrokeCap.Round)
            }
        }
        AnimatedVisibility(open) { Column(Modifier.padding(start = 16.dp, end = 16.dp, bottom = 16.dp), verticalArrangement = Arrangement.spacedBy(12.dp), content = content) }
    }
}

/** a heading with an optional action at its right */
@Composable
fun Heading(title: String, action: (@Composable () -> Unit)? = null) {
    Row(Modifier.fillMaxWidth().padding(top = 12.dp), verticalAlignment = Alignment.CenterVertically) { Text(title, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium); action?.invoke() }
}
