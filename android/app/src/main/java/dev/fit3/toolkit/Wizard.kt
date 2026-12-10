package dev.fit3.toolkit

import android.annotation.SuppressLint
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.net.Uri
import android.os.BatteryManager
import android.provider.Settings
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.selection.selectable
import androidx.compose.foundation.selection.toggleable
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.unit.dp

private fun phoneBattery(ctx: Context) = (ctx.getSystemService(Context.BATTERY_SERVICE) as BatteryManager).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
private val STEPS = listOf("Prepare", "Reset", "Connect", "Options", "Build", "Install", "Done")
private val small @Composable get() = MaterialTheme.typography.bodySmall
private val muted @Composable get() = MaterialTheme.colorScheme.onSurfaceVariant

/** The choices of the options step, kept on the phone */
private class Options(private val sp: android.content.SharedPreferences) {
    var keyboard by mutableStateOf(sp.getBoolean("keyboard", true)); var patches by mutableStateOf(sp.getBoolean("patches", true)); var verify by mutableStateOf(sp.getBoolean("verify", true))
    var langs by mutableStateOf((sp.getString("langs", "en") ?: "en").split(",").filter { it.isNotEmpty() })      // in the order the watch cycles them; the first is the fallback
    fun save() { sp.edit().putBoolean("keyboard", keyboard).putBoolean("patches", patches).putBoolean("verify", verify).putString("langs", langs.joinToString(",")).apply() }
    var prep by mutableStateOf(sp.getInt("prep", 0))                      // the three boxes of the first step, as bits
    fun prepSet(bit: Int, on: Boolean) { prep = if (on) prep or bit else prep and bit.inv(); sp.edit().putInt("prep", prep).apply() }
    val variant get() = if (keyboard) "keyboard" else "plain"
}

/** The first tab: from a watch on stock firmware to the hub, one step at a time. The step and the choices are kept on the phone, so the wizard can be left and resumed. */
@Composable
fun ColumnScope.Setup(addr: String, setAddr: (String) -> Unit, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current
    val sp = remember { ctx.getSharedPreferences("fit3", Context.MODE_PRIVATE) }; val opt = remember { Options(sp) }
    var step by remember { mutableIntStateOf(sp.getInt("step", 0).coerceIn(0, STEPS.lastIndex)) }
    fun go(n: Int) { step = n.coerceIn(0, STEPS.lastIndex); sp.edit().putInt("step", step).apply() }
    var tested by remember { mutableStateOf(sp.getString("tested", "") == addr && addr.isNotEmpty()) }
    val stock by Ops.stock.collectAsState(); val built by Ops.built.collectAsState(); val manifest = remember { Ops.manifest(ctx) }
    LaunchedEffect(Unit) { if (Ops.stock.value == null && Ops.stockFile(ctx).exists()) OpService.run(ctx) { Ops.refreshStock(ctx) } }

    var canNext = true
    Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) { Stepper(STEPS, step) }
    Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(horizontal = 16.dp, vertical = 8.dp), verticalArrangement = Arrangement.spacedBy(16.dp)) {
        when (step) {
            0 -> canNext = StepPrepare(stock, busy, opt)
            1 -> canNext = StepReset()
            2 -> canNext = StepConnect(addr, setAddr, ok, busy, tested) { tested = true; sp.edit().putString("tested", addr).apply() }
            3 -> canNext = StepOptions(manifest, opt)
            4 -> canNext = StepBuild(manifest, opt, built, stock, busy)
            5 -> canNext = StepInstall(addr, ok, busy, built, opt)
            else -> StepDone(opt.patches) { go(3) }
        }
    }
    HorizontalDivider()
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        SecondaryButton({ go(step - 1) }, Modifier.weight(1f), enabled = step > 0 && !busy) { Text("Back") }
        if (step < STEPS.lastIndex) PrimaryButton({ go(step + 1) }, Modifier.weight(1f), enabled = canNext && !busy) { Text("Next") }
        else PrimaryButton({ go(0) }, Modifier.weight(1f)) { Text("Start over") }
    }
}

@Composable
private fun StepPrepare(stock: StockInfo?, busy: Boolean, opt: Options): Boolean {
    val ctx = LocalContext.current; var consent by remember { mutableStateOf(false) }
    Text("Tick each one when it is true:", style = MaterialTheme.typography.bodyLarge)
    CheckRow(opt.prep and 1 != 0, { opt.prepSet(1, it) }) { Text("The watch runs firmware R390XXU0AZA3, exactly. Check it here:", style = MaterialTheme.typography.bodyMedium); MenuPath("Settings", "About band", "Software information") }
    CheckRow(opt.prep and 2 != 0, { opt.prepSet(2, it) }) { Text("The watch is at 50 % or more, the phone at 30 % or more.", style = MaterialTheme.typography.bodyMedium) }
    CheckRow(opt.prep and 4 != 0, { opt.prepSet(4, it) }) { Text("Galaxy Wearable is closed.", style = MaterialTheme.typography.bodyMedium) }
    HorizontalDivider()
    Text("Stock package", style = MaterialTheme.typography.titleMedium)
    Text("Samsung's stock-aza3.bin. It stays on this phone and is not part of this app. Keep a copy: it is your way back.", style = small, color = muted)
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        uri ?: return@rememberLauncherForActivityResult
        OpService.run(ctx) { Ops.guard("Copy the stock package") { ctx.contentResolver.openInputStream(uri)!!.use { i -> Ops.stockFile(ctx).outputStream().use { i.copyTo(it) } }; Ops.refreshStockNow(ctx) } }
    }
    PrimaryButton({ pick.launch(arrayOf("*/*")) }, enabled = !busy) { Text("Choose the file") }
    TextButton({ consent = true }, Modifier.fillMaxWidth(), enabled = !busy) { Text("or download it from a third party…") }
    stock?.let {
        if (it.ok) Notice(Tone.Good, "R390XXU0AZA3 package, ${it.size / 1_000_000.0} MB".replace(Regex("(\\.\\d)\\d+"), "$1")) {
            Text(if (it.known) "Matches the SHA-256 recorded in the docs." else "A different copy than the documented one; structure and checksums are right.", style = small)
            Text(it.sha256, style = MaterialTheme.typography.labelSmall) }
        else Notice(Tone.Warn, "Not usable") { Text(it.why, style = small) }
    }
    if (consent) AlertDialog({ consent = false }, title = { Text("Download from a third party?") },
        text = { Text("The file comes from the fit3-flasher project on GitHub, which is not ours and has no licence. GitHub sees the request. Prefer your own copy. The file is checked afterwards.") },
        confirmButton = { TextButton({ consent = false; OpService.run(ctx) { Ops.downloadStock(ctx) } }) { Text("Download") } }, dismissButton = { TextButton({ consent = false }) { Text("Cancel") } })
    return stock?.ok == true && opt.prep == 7
}

@Composable
private fun StepReset(): Boolean {
    var sure by remember { mutableStateOf(false) }
    Notice(Tone.Warn, "A factory reset erases the watch") { Text("Watch faces, settings and data are lost. You pair the watch again afterwards.", style = MaterialTheme.typography.bodyMedium) }
    Text("A watch on Samsung's firmware accepts our upload only on its setup screen, the one after a reset.", style = MaterialTheme.typography.bodyMedium)
    Bullet("On the watch, open:") { MenuPath("Settings", "General", "Reset"); Text("The name may differ by version.", style = small, color = muted) }
    Bullet("Confirm, wait for the restart and leave it on the welcome screen.")
    CheckRow(sure, { sure = it }) { Text("The watch is on its setup screen, or already runs this toolkit.", style = MaterialTheme.typography.bodyMedium) }
    return sure
}

@SuppressLint("MissingPermission")
@Composable
private fun StepConnect(addr: String, setAddr: (String) -> Unit, ok: Boolean, busy: Boolean, tested: Boolean, onTested: () -> Unit): Boolean {
    val ctx = LocalContext.current
    val status by Ops.status.collectAsState()
    Text("Pair the watch in Android's Bluetooth settings (not in Galaxy Wearable). The upload needs it.", style = MaterialTheme.typography.bodyLarge)
    SecondaryButton({ ctx.startActivity(Intent(Settings.ACTION_BLUETOOTH_SETTINGS)) }) { Text("Open Bluetooth settings", maxLines = 1) }
    DevicePicker(addr, setAddr)
    HorizontalDivider()
    PrimaryButton({ OpService.run(ctx) { Ops.listSlots(ctx, addr); onTested() } }, enabled = ok && !busy) { Text("Test the connection") }
    Text("Reads only. The address stays on this phone.", style = small, color = muted)
    if (tested) Notice(Tone.Good, "The watch answered") else if (status.contains("failed")) Notice(Tone.Warn, "No answer") { Text("Is it on the setup screen, paired, with Galaxy Wearable closed? Details in Debug → Log.", style = small) }
    return ok && tested
}

@OptIn(ExperimentalLayoutApi::class)
@Composable
private fun StepOptions(manifest: Manifest?, opt: Options): Boolean {
    if (manifest == null) { Notice(Tone.Warn, "No loaders in this app") { Text("Built with -PskipVariants: it cannot build a package. Upload a ready one in Debug.", style = small) }; return false }
    val kb = manifest.variant("keyboard"); val plain = manifest.variant("plain"); val v = if (opt.keyboard) kb else plain
    SwitchRow("Reply keyboard", opt.keyboard, { opt.keyboard = it; opt.save() }, "Write replies to notifications on the watch.")
    if (opt.keyboard) {
        var pick by remember { mutableStateOf(false) }
        val chosenNames = opt.langs.mapNotNull { id -> kb.languages.firstOrNull { it.id == id }?.name }.joinToString(", ")      // in the order picked: the first is the fallback
        Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant, contentColor = MaterialTheme.colorScheme.onSurfaceVariant)) {
            Row(Modifier.padding(start = 16.dp, top = 8.dp, bottom = 8.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Text("Languages (${opt.langs.size} of ${kb.languages.size})", style = MaterialTheme.typography.labelMedium); Text(chosenNames.ifEmpty { "None chosen" }, style = MaterialTheme.typography.titleSmall, maxLines = 2) }
                TextButton({ pick = true }, Modifier.heightIn(min = 48.dp)) { Text("Change") }
            }
        }
        if (pick) AlertDialog({ pick = false }, title = { Text("Reply keyboard languages") },
            text = { Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(8.dp)) {
                FlowRow(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    kb.languages.forEach { l -> val on = l.id in opt.langs; FilterChip(on, { opt.langs = if (on) opt.langs - l.id else opt.langs + l.id; opt.save() }, label = { Text(l.name) },
                        colors = FilterChipDefaults.filterChipColors(selectedContainerColor = MaterialTheme.colorScheme.primaryContainer, selectedLabelColor = MaterialTheme.colorScheme.onPrimaryContainer)) }
                }
                Text("The first one you pick is the fallback when the watch's language has no layout.", style = small, color = muted)
            } },
            confirmButton = { TextButton({ pick = false }) { Text("Done") } },
            dismissButton = { Row { TextButton({ opt.langs = kb.languages.map { it.id }; opt.save() }) { Text("All") }; TextButton({ opt.langs = emptyList(); opt.save() }) { Text("None") } } })
        if (opt.langs.isEmpty()) Text("Pick at least one language.", style = small, color = MaterialTheme.colorScheme.error)
        else Text("The watch follows its system language. Fallback: ${kb.languages.first { it.id == opt.langs.first() }.name}.", style = small, color = muted)
    }
    HorizontalDivider()
    SwitchRow("Bluetooth patches", opt.patches, { opt.patches = it; opt.save() },
        if (opt.patches) "Needed to install apps from a phone or PC. Anyone in Bluetooth range can reach the watch." else "Off: stock Bluetooth. Installing apps later needs another factory reset.")
    HorizontalDivider()
    Text("Flash used: ${v.freeUsed / 1000} of ${v.free / 1000} kB", style = small, color = muted)
    LinearProgressIndicator(progress = { v.freeUsed.toFloat() / v.free }, Modifier.fillMaxWidth())
    return !opt.keyboard || opt.langs.isNotEmpty()
}

/** the layouts of the picked languages, each once, in the order of the first pick (the first is the fallback) */
private fun layouts(m: Manifest?, picked: List<String>): List<String> {
    val all = m?.variant("keyboard")?.languages ?: return emptyList()
    return picked.mapNotNull { id -> all.firstOrNull { it.id == id }?.layout }.distinct()
}

@Composable
private fun StepBuild(manifest: Manifest?, opt: Options, built: String?, stock: StockInfo?, busy: Boolean): Boolean {
    val ctx = LocalContext.current
    LaunchedEffect(Unit) { if (Ops.built.value == null && Ops.packageFile(ctx).exists()) Ops.built.value = try { Ops.checkPackage(ctx, Ops.packageFile(ctx).path) } catch (_: Exception) { null } }
    val names = manifest?.variant("keyboard")?.let { k -> opt.langs.mapNotNull { id -> k.languages.firstOrNull { it.id == id }?.name } }?.joinToString(", ")
    Text("Your stock file plus our loader, patched on this phone.", style = MaterialTheme.typography.bodyLarge)
    Bullet(if (opt.keyboard) "Reply keyboard: $names" else "No reply keyboard")
    Bullet(if (opt.patches) "Bluetooth patches on" else "Bluetooth patches off")
    PrimaryButton({ OpService.run(ctx) { Ops.buildPackage(ctx, opt.variant, opt.patches, if (opt.keyboard) layouts(manifest, opt.langs) else null) } }, enabled = stock?.ok == true && manifest != null && !busy) { Text(if (built == null) "Build the package" else "Build again") }
    if (built != null) Notice(Tone.Good, "Built and checked") {
        Text("Every checksum, the stock updater and the version are right.", style = small)
        Text("${Ops.packageFile(ctx).length() / 1000} kB · $built", style = MaterialTheme.typography.labelSmall) }
    return built != null
}

@Composable
private fun StepInstall(addr: String, ok: Boolean, busy: Boolean, built: String?, opt: Options): Boolean {
    val ctx = LocalContext.current; var s by remember { mutableIntStateOf(0) }; var typed by remember { mutableStateOf("") }
    val path = Ops.packageFile(ctx).path
    Text("Uploads the package, then starts the update. It cannot be cancelled.", style = MaterialTheme.typography.bodyLarge)
    SwitchRow("Read back and compare", opt.verify, { opt.verify = it; opt.save() }, if (opt.verify) "Checks every byte on the watch before installing. Takes about as long again." else "Skipped: installs after the upload's own checks only.")
    DangerButton({ s = 1 }, enabled = ok && built != null && !busy) { Text("Install") }
    Notice(Tone.Info, "Do not touch the watch afterwards") { Text("It restarts several times. Wait until it shows the setup screen or a watch face.", style = small) }
    if (s == 1) AlertDialog({ s = 0 }, title = { Text("Start the update?") },
        text = { Text("The watch must be at 50 % or more (the phone is at ${phoneBattery(ctx)} %). It takes several minutes and cannot be cancelled.") },
        confirmButton = { TextButton({ s = 2; typed = "" }) { Text("Continue") } }, dismissButton = { TextButton({ s = 0 }) { Text("Cancel") } })
    if (s == 2) AlertDialog({ s = 0 }, title = { Text("Type FLASH to confirm") }, text = { OutlinedTextField(typed, { typed = it }, singleLine = true) },
        confirmButton = { TextButton({ s = 0; OpService.run(ctx) { Ops.flash(ctx, addr, path, opt.verify, true) } }, enabled = typed.trim() == "FLASH" && phoneBattery(ctx) >= 30) { Text("Flash") } },
        dismissButton = { TextButton({ s = 0 }) { Text("Cancel") } })
    val status by Ops.status.collectAsState()
    return status.startsWith("Flash: done")
}

@Composable
private fun StepDone(patches: Boolean, buildWithout: () -> Unit) {
    Notice(Tone.Good, "When the watch is back, you are done") { Text("World Clock in the app list is now the Application Hub.", style = MaterialTheme.typography.bodyMedium) }
    Bullet("Install apps in the Apps tab.")
    Bullet("To use Samsung's app again, pair the watch in Galaxy Wearable. Close it before using this one.")
    if (patches) {
        HorizontalDivider()
        Text("Close the door (optional)", style = MaterialTheme.typography.titleSmall)
        Text("The Bluetooth patches leave the watch open to anyone in range. Build again with them off once you no longer need to install apps. Installing later then needs a factory reset.", style = small, color = muted)
        SecondaryButton(buildWithout) { Text("Change the options") }
    }
}

/**
 * The chosen watch as one row with a Change button; the paired devices are in a dialog (the ones named like a Galaxy Fit first, the rest under their own heading), so the list never pushes the
 * next button off the screen. The one Fit is chosen when nothing is chosen yet.
 */
@SuppressLint("MissingPermission")
@Composable
fun DevicePicker(addr: String, set: (String) -> Unit) {
    val ctx = LocalContext.current; var open by remember { mutableStateOf(false) }; var refresh by remember { mutableIntStateOf(0) }
    val bonded = remember(refresh, open) { try { (ctx.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager).adapter?.bondedDevices?.toList() ?: emptyList() } catch (_: SecurityException) { emptyList() } }
    val (fits, others) = bonded.sortedBy { (it.name ?: it.address).lowercase() }.partition { Regex("galaxy\\s*fit|fit\\s*3", RegexOption.IGNORE_CASE).containsMatchIn(it.name ?: "") }
    LaunchedEffect(bonded.size) { if (addr.isEmpty() && fits.size == 1) set(fits[0].address) }
    val chosen = bonded.firstOrNull { it.address == addr }
    Card(Modifier.fillMaxWidth(), colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surfaceVariant, contentColor = MaterialTheme.colorScheme.onSurfaceVariant)) {
        Row(Modifier.padding(start = 16.dp, top = 8.dp, bottom = 8.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { Text("Watch", style = MaterialTheme.typography.labelMedium); Text(chosen?.name ?: if (addr.isEmpty()) "None chosen" else addr, style = MaterialTheme.typography.titleSmall, maxLines = 1) }
            TextButton({ open = true }, Modifier.heightIn(min = 48.dp)) { Text("Change") }
        }
    }
    if (open) AlertDialog({ open = false }, title = { Text("Paired devices") },
        text = {
            Column(Modifier.verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                @Composable fun entry(d: android.bluetooth.BluetoothDevice) = Row(Modifier.fillMaxWidth().heightIn(min = 52.dp).selectable(d.address == addr, role = Role.RadioButton, onClick = { set(d.address); open = false }), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    RadioButton(d.address == addr, null); Text(d.name ?: d.address, style = MaterialTheme.typography.bodyLarge) }
                if (bonded.isEmpty()) Text("No paired devices yet.", style = small, color = muted)
                else if (fits.isEmpty()) Text("No paired Galaxy Fit found. Pair the watch, then tap Refresh.", style = small, color = muted)
                fits.forEach { entry(it) }
                if (others.isNotEmpty()) { Text("Other paired devices", style = MaterialTheme.typography.labelLarge, color = muted, modifier = Modifier.padding(top = 12.dp, bottom = 4.dp)); others.forEach { entry(it) } }
            }
        },
        confirmButton = { TextButton({ open = false }) { Text("Close") } }, dismissButton = { TextButton({ refresh++ }) { Text("Refresh") } })
}
