package dev.fit3.toolkit

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.BatteryManager
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import java.io.File

private val ADDR_RE = Regex("([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")
private fun phoneBattery(ctx: Context) = (ctx.getSystemService(Context.BATTERY_SERVICE) as BatteryManager).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
private val muted @Composable get() = MaterialTheme.colorScheme.onSurfaceVariant

/** Tools for working on the toolkit itself. Folded away, one tap each. */
@Composable
fun Debug(addr: String, setAddr: (String) -> Unit, ok: Boolean, busy: Boolean) {
    Section("Connection", expanded = true) { Connection(addr, setAddr) }
    Section("Firmware package") { Firmware(addr, ok, busy) }
    Section("Pull a file") { Pull(addr, ok, busy) }
    Section("Log", expanded = true) { LogView() }
}

@Composable
private fun Connection(addr: String, set: (String) -> Unit) {
    DevicePicker(addr, set)
    OutlinedTextField(addr, set, label = { Text("Address") }, placeholder = { Text("AA:BB:CC:DD:EE:FF") }, singleLine = true, modifier = Modifier.fillMaxWidth(), isError = addr.isNotEmpty() && !ADDR_RE.matches(addr),
        supportingText = { Text("After the Bluetooth patches the watch is not visible in scans, so it can be typed in.") })
    Text("Close Samsung's Galaxy Wearable first: the watch accepts one client at a time.", style = MaterialTheme.typography.bodySmall, color = muted)
}

@Composable
private fun Firmware(addr: String, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current
    var path by remember { mutableStateOf<String?>(null) }; var info by remember { mutableStateOf<Pair<Boolean, String>?>(null) }
    var step by remember { mutableIntStateOf(0) }; var typed by remember { mutableStateOf("") }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        uri ?: return@rememberLauncherForActivityResult
        val f = File(ctx.cacheDir, "package.bin"); ctx.contentResolver.openInputStream(uri)!!.use { i -> f.outputStream().use { i.copyTo(it) } }
        try { info = true to Ops.checkPackage(ctx, f.path); path = f.path } catch (e: Exception) { info = false to (e.message ?: "refused"); path = null }
    }
    Text("A ready package from your PC. It must pass every check (CRCs, stock updater, version R390XXU0AZA3) before anything is sent.", style = MaterialTheme.typography.bodyMedium)
    SecondaryButton({ pick.launch(arrayOf("*/*")) }, enabled = !busy) { Text("Choose a package (.bin)") }
    val built by Ops.built.collectAsState()
    if (built != null) SecondaryButton({ val f = Ops.packageFile(ctx); try { info = true to Ops.checkPackage(ctx, f.path); path = f.path } catch (e: Exception) { info = false to (e.message ?: "refused"); path = null } }, enabled = !busy) { Text("Use the package built in Setup") }
    info?.let { (good, text) -> if (good) Notice(Tone.Good, "Checks passed") { Text(text, style = MaterialTheme.typography.labelSmall) } else Notice(Tone.Warn, "Refused, nothing will be sent") { Text(text, style = MaterialTheme.typography.bodySmall) } }
    val p = path
    if (p != null) {
        PrimaryButton({ OpService.run(ctx) { Ops.flash(ctx, addr, p, true, false) } }, enabled = ok && !busy) { Text("Upload and compare") }
        Text("Installs nothing.", style = MaterialTheme.typography.bodySmall, color = muted)
        DangerButton({ step = 1 }, enabled = ok && !busy) { Text("Start the update…") }
    }
    Text("An interrupted upload installs nothing; run it again. If the watch then refuses writes, restart it.", style = MaterialTheme.typography.bodySmall, color = muted)
    if (step == 1) AlertDialog({ step = 0 }, title = { Text("Start the update?") },
        text = { Text("The watch must be at 50 % or more (the phone is at ${phoneBattery(ctx)} %). The package is uploaded and compared first. The update takes several minutes and cannot be cancelled.") },
        confirmButton = { TextButton({ step = 2; typed = "" }) { Text("Continue") } }, dismissButton = { TextButton({ step = 0 }) { Text("Cancel") } })
    if (step == 2) AlertDialog({ step = 0 }, title = { Text("Type FLASH to confirm") }, text = { OutlinedTextField(typed, { typed = it }, singleLine = true) },
        confirmButton = { TextButton({ step = 0; OpService.run(ctx) { Ops.flash(ctx, addr, p!!, true, true) } }, enabled = typed.trim() == "FLASH" && phoneBattery(ctx) >= 30) { Text("Flash") } },
        dismissButton = { TextButton({ step = 0 }) { Text("Cancel") } })
}

private val PULL_OK = Regex("/nand/system/(font|image)/[^/]+")

@Composable
private fun Pull(addr: String, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current; var path by remember { mutableStateOf("") }; val valid = PULL_OK.matches(path.trim())
    Text("Copies a font or image file from the watch to this phone (read only). The files are Samsung's: keep them to yourself.", style = MaterialTheme.typography.bodyMedium)
    OutlinedTextField(path, { path = it }, singleLine = true, modifier = Modifier.fillMaxWidth(), label = { Text("File on the watch") }, placeholder = { Text("/nand/system/image/…") },
        isError = path.isNotBlank() && !valid, supportingText = { Text(if (path.isNotBlank() && !valid) "A file, not a folder, under /nand/system/font/ or /nand/system/image/" else "Under /nand/system/font/ or /nand/system/image/") })
    listOf("/nand/system/image/app_worldclock.res", "/nand/system/font/FONT_ROBOTO_22_GBK_en.bin").forEach { p -> TextButton({ path = p }, Modifier.heightIn(min = 48.dp)) { Text(p.substringAfterLast('/')) } }
    PrimaryButton({ OpService.run(ctx) { Ops.pull(ctx, addr, listOf(path.trim())) } }, enabled = ok && valid && !busy) { Text("Pull") }
    Text("Saved in ${ctx.getExternalFilesDir("pulled")}", style = MaterialTheme.typography.bodySmall, color = muted)
}

@Composable
private fun LogView() {
    val ctx = LocalContext.current; val lines by Ops.log.collectAsState()
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        SecondaryButton({ ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, lines.joinToString("\n")), "Share log")) }, Modifier.weight(1f), enabled = lines.isNotEmpty()) { Text("Share") }
        SecondaryButton({ Ops.log.value = emptyList() }, Modifier.weight(1f), enabled = lines.isNotEmpty()) { Text("Clear") }
    }
    if (lines.isEmpty()) Text("Nothing logged yet.", style = MaterialTheme.typography.bodySmall, color = muted)
    else Surface(shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.surfaceContainerHighest) {
        Text(lines.joinToString("\n"), Modifier.horizontalScroll(rememberScrollState()).padding(12.dp), style = MaterialTheme.typography.labelSmall, fontFamily = FontFamily.Monospace, softWrap = false)
    }
    Text("Time-stamped logs of every operation: ${ctx.getExternalFilesDir("logs")}", style = MaterialTheme.typography.bodySmall, color = muted)
}
