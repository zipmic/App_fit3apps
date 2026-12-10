package dev.fit3.toolkit

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.BatteryManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import java.io.File

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val perms = buildList {
            if (Build.VERSION.SDK_INT >= 31) add(Manifest.permission.BLUETOOTH_CONNECT)
            if (Build.VERSION.SDK_INT >= 33) add(Manifest.permission.POST_NOTIFICATIONS)
        }
        if (perms.isNotEmpty()) registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {}.launch(perms.toTypedArray())
        setContent { MaterialTheme { Surface { App() } } }
    }
}

private fun prefs(c: Context) = c.getSharedPreferences("fit3", Context.MODE_PRIVATE)          // the watch's address stays here, on this phone only
private val ADDR_RE = Regex("([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")

@Composable
fun App() {
    val ctx = LocalContext.current
    var tab by remember { mutableIntStateOf(0) }
    var addr by remember { mutableStateOf(prefs(ctx).getString("addr", "") ?: "") }
    val tabs = listOf("Setup", "Apps", "Debug")
    val busy by Ops.busy.collectAsState(); val status by Ops.status.collectAsState(); val prog by Ops.progress.collectAsState()
    Column(Modifier.fillMaxSize().systemBarsPadding()) {
        ScrollableTabRow(selectedTabIndex = tab, edgePadding = 8.dp) { tabs.forEachIndexed { i, t -> Tab(tab == i, { tab = i }, text = { Text(t) }) } }
        if (busy || status.isNotEmpty()) Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
            Text(status, style = MaterialTheme.typography.bodyMedium)
            prog?.let { (l, d, t) -> if (t > 0) { LinearProgressIndicator(progress = { d.toFloat() / t }, Modifier.fillMaxWidth()); Text("$l $d / $t B", style = MaterialTheme.typography.labelSmall) } }
        }
        Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            val ok = ADDR_RE.matches(addr)
            when (tab) {
                0 -> Setup(addr, { addr = it; prefs(ctx).edit().putString("addr", it).apply() }, ok, busy)
                1 -> Apps(addr, ok, busy)
                else -> {
                    Connection(addr) { addr = it; prefs(ctx).edit().putString("addr", it).apply() }
                    HorizontalDivider(); Text("Firmware package (advanced)", style = MaterialTheme.typography.titleMedium); Firmware(addr, ok, busy)
                    HorizontalDivider(); Text("Pull a file from the watch", style = MaterialTheme.typography.titleMedium); Pull(addr, ok, busy)
                    HorizontalDivider(); Text("Log", style = MaterialTheme.typography.titleMedium); LogView()
                }
            }
        }
    }
}

@SuppressLint("MissingPermission")
@Composable
fun Connection(addr: String, set: (String) -> Unit) {
    val ctx = LocalContext.current
    Text("The watch must be switched on, with the toolkit's Bluetooth patches installed. After the patches the watch is not visible in scans, so enter its address (Settings → About on the watch, or the paired-devices list below).")
    OutlinedTextField(addr, set, label = { Text("Watch Bluetooth address AA:BB:CC:DD:EE:FF") }, singleLine = true, modifier = Modifier.fillMaxWidth(), isError = addr.isNotEmpty() && !ADDR_RE.matches(addr))
    val bonded = remember { try { (ctx.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager).adapter?.bondedDevices?.toList() ?: emptyList() } catch (_: SecurityException) { emptyList() } }
    if (bonded.isNotEmpty()) Text("Paired devices", style = MaterialTheme.typography.titleSmall)
    bonded.forEach { d -> OutlinedButton({ set(d.address) }, Modifier.fillMaxWidth()) { Text("${d.name ?: "?"}  ${d.address}") } }
    Text("Close Samsung's Galaxy Wearable app first: the watch accepts one client at a time. The first flash from a stock watch needs the watch paired with this phone.", style = MaterialTheme.typography.bodySmall)
}

@Composable
fun Apps(addr: String, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current; val slots by Ops.slots.collectAsState()
    var picked by remember { mutableStateOf<Triple<String, ByteArray, String>?>(null) }   // label, bytes, description
    var removing by remember { mutableIntStateOf(-1) }; var error by remember { mutableStateOf("") }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        uri ?: return@rememberLauncherForActivityResult
        val data = ctx.contentResolver.openInputStream(uri)!!.use { it.readBytes() }
        try { val (n, img, rel) = Ops.checkF3x(ctx, data); picked = Triple(uri.lastPathSegment ?: "app.f3x", data, "$n: image $img B, $rel relocations, CRC ok"); error = "" }
        catch (e: Exception) { picked = null; error = "Not a valid .f3x for this firmware: ${e.message}" }
    }
    Button({ OpService.run(ctx) { Ops.listSlots(ctx, addr) } }, enabled = ok && !busy) { Text("Read the 16 slots (read only)") }
    slots.forEachIndexed { i, s -> Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        Text("slot %2d  %s".format(i, if (s.isEmpty()) "-" else if (s == "free") "free (not an app)" else s), Modifier.weight(1f))
        if (s.isNotEmpty() && s != "free") TextButton({ removing = i }, enabled = ok && !busy) { Text("Remove") } } }
    val bundled = remember { Ops.bundledApps(ctx) }
    if (bundled.isNotEmpty()) {
        HorizontalDivider(); Text("Example apps (built into this app)", style = MaterialTheme.typography.titleSmall)
        bundled.forEach { (asset, name) -> OutlinedButton({ OpService.run(ctx) { Ops.install(ctx, addr, Ops.readAsset(ctx, asset), name, -1, false) } }, enabled = ok && !busy, modifier = Modifier.fillMaxWidth()) { Text("Install $name") } }
        HorizontalDivider()
    }
    OutlinedButton({ pick.launch(arrayOf("*/*")) }, enabled = !busy) { Text("Choose a .f3x file") }
    if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
    picked?.let { (label, data, desc) ->
        Text(desc)
        Button({ OpService.run(ctx) { Ops.install(ctx, addr, data, label, -1, false) } }, enabled = ok && !busy) { Text("Install (first free slot, or update the app of the same name)") }
    }
    if (removing >= 0) AlertDialog({ removing = -1 }, title = { Text("Remove slot $removing?") }, text = { Text("The slot is overwritten with a tombstone (F3X-GONE); the hub ignores it.") },
        confirmButton = { TextButton({ val s = removing; removing = -1; OpService.run(ctx) { Ops.remove(ctx, addr, s) } }) { Text("Remove") } }, dismissButton = { TextButton({ removing = -1 }) { Text("Cancel") } })
}

private fun phoneBattery(ctx: Context) = (ctx.getSystemService(Context.BATTERY_SERVICE) as BatteryManager).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)

@Composable
fun Firmware(addr: String, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current
    var path by remember { mutableStateOf<String?>(null) }; var info by remember { mutableStateOf("") }
    var step by remember { mutableIntStateOf(0) }; var typed by remember { mutableStateOf("") }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        uri ?: return@rememberLauncherForActivityResult
        val f = File(ctx.cacheDir, "package.bin"); ctx.contentResolver.openInputStream(uri)!!.use { i -> f.outputStream().use { i.copyTo(it) } }
        try { info = "OK: validate_fwd passed, sha256 ${Ops.checkPackage(ctx, f.path).take(16)}…"; path = f.path } catch (e: Exception) { info = "Refused, nothing will be sent:\n${e.message}"; path = null }
    }
    Text("A package must pass every check of validate_fwd (CRCs, stock updater, version R390XXU0AZA3) before anything is sent. Keep the stock package: it is the way back.")
    OutlinedButton({ pick.launch(arrayOf("*/*")) }, enabled = !busy) { Text("Choose a package (.bin)") }
    if (info.isNotEmpty()) Text(info)
    val p = path
    if (p != null) {
        Button({ OpService.run(ctx) { Ops.flash(ctx, addr, p, true, false) } }, enabled = ok && !busy) { Text("Upload + read back and compare (installs nothing)") }
        Button({ step = 1 }, enabled = ok && !busy, colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)) { Text("Start the update…") }
    }
    Text("If a session is interrupted (the app is killed, the phone goes out of range) the watch may refuse writes until it is restarted; an interrupted upload installs nothing, run it again.", style = MaterialTheme.typography.bodySmall)
    if (step == 1) AlertDialog({ step = 0 }, title = { Text("Start the update?") },
        text = { Text("Phone battery ${phoneBattery(ctx)} % (the watch's battery cannot be read from here: it must be at 50 % or more). The update cannot be cancelled and takes several minutes. Do not switch the watch off. The package is uploaded and read back first.") },
        confirmButton = { TextButton({ step = 2; typed = "" }) { Text("Continue") } }, dismissButton = { TextButton({ step = 0 }) { Text("Cancel") } })
    if (step == 2) AlertDialog({ step = 0 }, title = { Text("Type FLASH to confirm") },
        text = { OutlinedTextField(typed, { typed = it }, singleLine = true) },
        confirmButton = { TextButton({ step = 0; OpService.run(ctx) { Ops.flash(ctx, addr, p!!, true, true) } }, enabled = typed.trim() == "FLASH" && phoneBattery(ctx) >= 30) { Text("Flash") } },
        dismissButton = { TextButton({ step = 0 }) { Text("Cancel") } })
}

@Composable
fun Pull(addr: String, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current; var path by remember { mutableStateOf("/nand/system/image/") }
    Text("Reads a file from the watch (read only). Only /nand/system/font/ and /nand/system/image/ are accepted. The files are Samsung's: keep them on your device.")
    OutlinedTextField(path, { path = it }, singleLine = true, modifier = Modifier.fillMaxWidth(), label = { Text("Path on the watch") })
    Button({ OpService.run(ctx) { Ops.pull(ctx, addr, listOf(path.trim())) } }, enabled = ok && !busy) { Text("Pull") }
    Text("Saved in: ${ctx.getExternalFilesDir("pulled")}", style = MaterialTheme.typography.bodySmall)
}

@Composable
fun LogView() {
    val ctx = LocalContext.current; val lines by Ops.log.collectAsState()
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton({ ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, lines.joinToString("\n")), "Share log")) }, enabled = lines.isNotEmpty()) { Text("Share") }
        OutlinedButton({ Ops.log.value = emptyList() }) { Text("Clear") }
    }
    Text("Full time-stamped logs: ${ctx.getExternalFilesDir("logs")}", style = MaterialTheme.typography.bodySmall)
    Text(lines.joinToString("\n"), style = MaterialTheme.typography.bodySmall, fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace)
}
