package dev.fit3.toolkit

import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

/** an .f3x file the user picked: what it is called on the watch, the bytes, and a one-line description */
private class Picked(val name: String, val data: ByteArray, val detail: String)

/** The Apps tab: what is on the watch, the example apps built into this app, and any .f3x file. Everything here needs the watch connected and the toolkit's firmware on it. */
@Composable
fun Apps(addr: String, setAddr: (String) -> Unit, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current; val slots by Ops.slots.collectAsState(); val bundled = remember { Ops.bundledApps(ctx) }
    var picked by remember { mutableStateOf<Picked?>(null) }; var removing by remember { mutableIntStateOf(-1) }; var error by remember { mutableStateOf("") }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        uri ?: return@rememberLauncherForActivityResult
        val data = ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes() }
        try { val (n, img, rel) = Ops.checkF3x(ctx, data); picked = Picked(n, data, "${data.size / 1000.0} kB, $rel relocations".replace(Regex("(\\.\\d)\\d+"), "$1")); error = "" }
        catch (e: Exception) { picked = null; error = e.message?.lineSequence()?.firstOrNull() ?: "unknown error" }
    }
    val installed = slots.mapIndexedNotNull { i, s -> if (s.isNotEmpty() && s != "free") i to s else null }
    val names = installed.map { it.second }.toSet()

    DevicePicker(addr, setAddr)
    if (!ok) Notice(Tone.Info, "Choose your watch first") { Text("Pair it, then pick it above. Setup → Connect explains how.", style = MaterialTheme.typography.bodySmall) }

    Heading("On the watch") { TextButton({ OpService.run(ctx) { Ops.listSlots(ctx, addr) } }, Modifier.heightIn(min = 48.dp), enabled = ok && !busy) { Text(if (slots.isEmpty()) "Read" else "Refresh") } }
    if (slots.isEmpty()) Text("Not read yet. Tap Read (it only reads).", style = MaterialTheme.typography.bodyMedium, color = MaterialTheme.colorScheme.onSurfaceVariant)
    else Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
        Column(Modifier.padding(vertical = 4.dp)) {
            if (installed.isEmpty()) Text("No apps installed.", Modifier.padding(16.dp), style = MaterialTheme.typography.bodyMedium)
            installed.forEachIndexed { k, (slot, name) ->
                if (k > 0) HorizontalDivider(Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.outlineVariant)
                Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f).padding(vertical = 8.dp)) { Text(name, style = MaterialTheme.typography.titleSmall); Text("Slot ${slot + 1} of ${slots.size}", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                    TextButton({ removing = slot }, Modifier.heightIn(min = 48.dp), enabled = ok && !busy, colors = ButtonDefaults.textButtonColors(contentColor = MaterialTheme.colorScheme.error)) { Text("Remove") }
                }
            }
        }
    }

    if (bundled.isNotEmpty()) {
        Heading("Example apps")
        Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceContainer)) {
            Column(Modifier.padding(vertical = 4.dp)) {
                bundled.forEachIndexed { k, app ->
                    if (k > 0) HorizontalDivider(Modifier.padding(horizontal = 16.dp), color = MaterialTheme.colorScheme.outlineVariant)
                    Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Column(Modifier.weight(1f).padding(vertical = 10.dp), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                            Text(app.name, style = MaterialTheme.typography.titleSmall); Text(app.description, style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                        FilledTonalButton({ OpService.run(ctx) { Ops.install(ctx, addr, Ops.readAsset(ctx, app.asset), app.name, -1, false) } }, Modifier.heightIn(min = 48.dp), enabled = ok && !busy) { Text(if (app.name in names) "Update" else "Install") }
                    }
                }
            }
        }
    }

    Heading("Your own app")
    Text("Any .f3x file built for this firmware (docs/f3x.md).", style = MaterialTheme.typography.bodySmall, color = MaterialTheme.colorScheme.onSurfaceVariant)
    SecondaryButton({ pick.launch(arrayOf("*/*")) }, enabled = !busy) { Text("Choose a .f3x file") }
    if (error.isNotEmpty()) Notice(Tone.Warn, "Not an app for this firmware") { Text(error, style = MaterialTheme.typography.bodySmall) }
    picked?.let { p ->
        Notice(Tone.Good, p.name) { Text(p.detail + ", checks passed", style = MaterialTheme.typography.bodySmall) }
        PrimaryButton({ OpService.run(ctx) { Ops.install(ctx, addr, p.data, p.name, -1, false) } }, enabled = ok && !busy) { Text(if (p.name in names) "Update ${p.name}" else "Install ${p.name}") }
    }

    if (removing >= 0) AlertDialog({ removing = -1 }, title = { Text("Remove ${slots.getOrNull(removing) ?: "app"}?") }, text = { Text("The app disappears from the hub. Its saved data stays on the watch.") },
        confirmButton = { TextButton({ val s = removing; removing = -1; OpService.run(ctx) { Ops.remove(ctx, addr, s) } }) { Text("Remove") } }, dismissButton = { TextButton({ removing = -1 }) { Text("Cancel") } })
}
