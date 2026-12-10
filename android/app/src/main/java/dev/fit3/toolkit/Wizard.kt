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
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp

private fun phoneBattery(ctx: Context) = (ctx.getSystemService(Context.BATTERY_SERVICE) as BatteryManager).getIntProperty(BatteryManager.BATTERY_PROPERTY_CAPACITY)
private val STEPS = listOf("Prepare", "Factory reset", "Connect", "Options", "Build", "Install", "Done")

/** The first tab: from a watch on stock firmware to the hub, one step at a time. The step and the choices are kept on the phone, so the wizard can be left and resumed. */
@Composable
fun Setup(addr: String, setAddr: (String) -> Unit, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current
    val sp = remember { ctx.getSharedPreferences("fit3", Context.MODE_PRIVATE) }
    var step by remember { mutableIntStateOf(sp.getInt("step", 0).coerceIn(0, STEPS.lastIndex)) }
    fun go(n: Int) { step = n.coerceIn(0, STEPS.lastIndex); sp.edit().putInt("step", step).apply() }
    var variant by remember { mutableStateOf(sp.getString("variant", "pl-en") ?: "pl-en") }
    var patches by remember { mutableStateOf(sp.getBoolean("patches", true)) }
    var tested by remember { mutableStateOf(sp.getString("tested", "") == addr && addr.isNotEmpty()) }
    val stock by Ops.stock.collectAsState(); val built by Ops.built.collectAsState(); val variants = remember { Ops.variants(ctx) }
    LaunchedEffect(Unit) { if (Ops.stock.value == null && Ops.stockFile(ctx).exists()) OpService.run(ctx) { Ops.refreshStock(ctx) } }

    Text("Step ${step + 1} of ${STEPS.size}: ${STEPS[step]}", style = MaterialTheme.typography.titleMedium)
    LinearProgressIndicator(progress = { (step + 1f) / STEPS.size }, Modifier.fillMaxWidth())
    var canNext = true
    when (step) {
        0 -> canNext = StepPrepare(stock, busy)
        1 -> canNext = StepReset()
        2 -> canNext = StepConnect(addr, setAddr, ok, busy, tested) { tested = true; sp.edit().putString("tested", addr).apply() }
        3 -> canNext = StepOptions(variants, variant, { variant = it; sp.edit().putString("variant", it).apply() }, patches) { patches = it; sp.edit().putBoolean("patches", it).apply() }
        4 -> canNext = StepBuild(variants, variant, patches, built, stock, busy)
        5 -> canNext = StepInstall(addr, ok, busy, built)
        else -> StepDone(patches, { go(3) })
    }
    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) {
        TextButton({ go(step - 1) }, enabled = step > 0 && !busy) { Text("Back") }
        if (step < STEPS.lastIndex) Button({ go(step + 1) }, enabled = canNext && !busy) { Text("Next") }
        else TextButton({ go(0) }) { Text("Start over") }
    }
}

@Composable
private fun StepPrepare(stock: StockInfo?, busy: Boolean): Boolean {
    val ctx = LocalContext.current; var consent by remember { mutableStateOf(false) }
    Text("What you need before you start:")
    Text("• A Galaxy Fit3 on firmware R390XXU0AZA3 exactly (on the watch: Settings → About band → Software information). Other versions are not supported and the build refuses them.\n" +
        "• The watch charged to 50 % or more, and this phone to 30 % or more.\n• Samsung's Galaxy Wearable app closed on the phone (the watch talks to one app at a time).\n" +
        "• The stock package stock-aza3.bin. It is Samsung's and is not in this app: you bring your own copy. Keep it afterwards, it is your way back.", style = MaterialTheme.typography.bodyMedium)
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        uri ?: return@rememberLauncherForActivityResult
        OpService.run(ctx) { Ops.guard("Copy the stock package") { ctx.contentResolver.openInputStream(uri)!!.use { i -> Ops.stockFile(ctx).outputStream().use { i.copyTo(it) } }; Ops.refreshStockNow(ctx) } }
    }
    OutlinedButton({ pick.launch(arrayOf("*/*")) }, enabled = !busy) { Text("Choose stock-aza3.bin") }
    OutlinedButton({ consent = true }, enabled = !busy) { Text("Download it instead…") }
    stock?.let {
        Text(if (it.ok) "✔ R390XXU0AZA3 package, ${it.size} bytes" + (if (it.known) ", the SHA-256 is the one recorded in the docs" else ", another copy than the documented one, but its structure and checksums are right")
            else "✘ Not usable: ${it.why}", color = if (it.ok) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.error)
        Text("sha256 ${it.sha256}", style = MaterialTheme.typography.labelSmall)
    }
    if (consent) AlertDialog({ consent = false }, title = { Text("Download from a third party?") },
        text = { Text("The stock package is Samsung's. It will be downloaded from the repository of the fit3-flasher project (github.com/yuriyurin/fit3-flasher), which is not ours and has no licence. " +
            "Nothing is sent about you, but GitHub sees the request. Prefer your own copy if you have one. The file is checked afterwards (structure, checksums, version).") },
        confirmButton = { TextButton({ consent = false; OpService.run(ctx) { Ops.downloadStock(ctx) } }) { Text("Download") } }, dismissButton = { TextButton({ consent = false }) { Text("Cancel") } })
    return stock?.ok == true
}

@Composable
private fun StepReset(): Boolean {
    var sure by remember { mutableStateOf(false) }
    Text("A watch that has only run Samsung's firmware accepts our upload only on its setup screen, the one it shows after a factory reset.")
    Text("⚠ A factory reset ERASES everything on the watch (watch faces, settings, data). Afterwards you pair it with the phone again, as a new watch.", color = MaterialTheme.colorScheme.error)
    Text("On the watch: Settings → General → Reset (the exact name depends on the version), confirm, wait until it restarts and shows the welcome / language screen. " +
        "Leave it on that screen. If the watch already runs this toolkit's firmware (it has the hub), you can skip the reset: tick the box below.", style = MaterialTheme.typography.bodyMedium)
    Row { Checkbox(sure, { sure = it }); Text("The watch is on its setup screen (or already runs the toolkit's firmware).", Modifier.padding(top = 12.dp)) }
    return sure
}

@SuppressLint("MissingPermission")
@Composable
private fun StepConnect(addr: String, setAddr: (String) -> Unit, ok: Boolean, busy: Boolean, tested: Boolean, onTested: () -> Unit): Boolean {
    val ctx = LocalContext.current; var refresh by remember { mutableIntStateOf(0) }
    val bonded = remember(refresh) { try { (ctx.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager).adapter?.bondedDevices?.toList() ?: emptyList() } catch (_: SecurityException) { emptyList() } }
    val status by Ops.status.collectAsState()
    Text("Pair the watch with this phone first (the upload needs it). Open the Bluetooth settings, pair \"Galaxy Fit3 …\" from the list of nearby devices, come back and tap Refresh. Do not connect it in Galaxy Wearable.")
    Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        OutlinedButton({ ctx.startActivity(Intent(Settings.ACTION_BLUETOOTH_SETTINGS)) }) { Text("Bluetooth settings") }
        OutlinedButton({ refresh++ }) { Text("Refresh") }
    }
    val fits = bonded.filter { (it.name ?: "").contains("Fit3", true) }
    (if (fits.isNotEmpty()) fits else bonded).forEach { d -> if (d.address == addr) Button({ setAddr(d.address) }, Modifier.fillMaxWidth()) { Text("✔ ${d.name ?: "?"}") } else OutlinedButton({ setAddr(d.address) }, Modifier.fillMaxWidth()) { Text(d.name ?: d.address) } }
    if (bonded.isEmpty()) Text("No paired devices yet.", style = MaterialTheme.typography.bodySmall)
    Text("The address stays on this phone. Another address can be typed in the Debug tab.", style = MaterialTheme.typography.bodySmall)
    Button({ OpService.run(ctx) { Ops.listSlots(ctx, addr); onTested() } }, enabled = ok && !busy) { Text("Test the connection (read only)") }
    if (tested) Text("✔ The watch answered.", color = MaterialTheme.colorScheme.primary) else if (status.contains("failed")) Text(status, color = MaterialTheme.colorScheme.error)
    return ok && tested
}

@Composable
private fun StepOptions(variants: List<Variant>?, variant: String, setVariant: (String) -> Unit, patches: Boolean, setPatches: (Boolean) -> Unit): Boolean {
    if (variants == null) { Text("This APK was built without the loaders (-PskipVariants): it cannot build a package. Upload a ready package in the Debug tab.", color = MaterialTheme.colorScheme.error); return false }
    Text("Reply keyboard (typing replies to notifications on the watch). More layouts use more of the watch's free flash:")
    variants.forEach { v -> Row { RadioButton(v.id == variant, { setVariant(v.id) }); Column(Modifier.padding(top = 4.dp)) { Text(v.label); Text("${v.size} B of code, ${v.freeUsed * 100 / v.free} % of the free flash in total", style = MaterialTheme.typography.labelSmall) } } }
    HorizontalDivider()
    Row { Switch(patches, setPatches); Text("  Bluetooth patches", Modifier.padding(start = 8.dp, top = 12.dp)) }
    Text(if (patches) "On (needed): without them nobody, you included, can install apps or flash again from a phone or PC. The price: the watch's serial service is open to anyone in Bluetooth range."
         else "Off: the watch's Bluetooth behaves like stock; installing apps from the phone then needs another factory reset. Use this only for the final package.", style = MaterialTheme.typography.bodySmall)
    Text("The entry replaced in the app list is World Clock, the one verified on a watch.", style = MaterialTheme.typography.bodySmall)
    return true
}

@Composable
private fun StepBuild(variants: List<Variant>?, variant: String, patches: Boolean, built: String?, stock: StockInfo?, busy: Boolean): Boolean {
    val ctx = LocalContext.current; val log by Ops.log.collectAsState()
    LaunchedEffect(Unit) { if (Ops.built.value == null && Ops.packageFile(ctx).exists()) Ops.built.value = try { Ops.checkPackage(ctx, Ops.packageFile(ctx).path) } catch (_: Exception) { null } }
    Text("The package is made here on the phone: your stock file plus our loader (${variants?.firstOrNull { it.id == variant }?.label ?: variant}${if (patches) "" else ", without Bluetooth patches"}). It takes a minute or two.")
    Button({ OpService.run(ctx) { Ops.buildPackage(ctx, variant, patches) } }, enabled = stock?.ok == true && variants != null && !busy) { Text(if (built == null) "Build the package" else "Build again") }
    if (built != null) {
        Text("✔ Built and checked (every checksum, the stock updater, the version).", color = MaterialTheme.colorScheme.primary)
        Text("sha256 $built\n${Ops.packageFile(ctx).length()} bytes", style = MaterialTheme.typography.labelSmall)
    } else log.takeLast(3).forEach { Text(it, style = MaterialTheme.typography.labelSmall) }
    return built != null
}

@Composable
private fun StepInstall(addr: String, ok: Boolean, busy: Boolean, built: String?): Boolean {
    val ctx = LocalContext.current; var s by remember { mutableIntStateOf(0) }; var typed by remember { mutableStateOf("") }
    val path = Ops.packageFile(ctx).path
    Text("1. Upload and compare: copies the package to the watch, reads it all back and compares every byte. Nothing is installed yet. Takes about as long as the upload (several minutes).")
    Button({ OpService.run(ctx) { Ops.flash(ctx, addr, path, true, false) } }, enabled = ok && built != null && !busy) { Text("Upload and compare (installs nothing)") }
    Text("2. Install: uploads, compares and then starts the update. It cannot be cancelled. Keep the phone next to the watch.")
    Button({ s = 1 }, enabled = ok && built != null && !busy, colors = ButtonDefaults.buttonColors(containerColor = MaterialTheme.colorScheme.error)) { Text("Install…") }
    Text("After it starts the watch restarts several times. Do not touch it for several minutes, until it shows the setup screen or its watch face.", style = MaterialTheme.typography.bodySmall)
    if (s == 1) AlertDialog({ s = 0 }, title = { Text("Start the update?") },
        text = { Text("Phone battery ${phoneBattery(ctx)} %. The watch must be at 50 % or more (it cannot be read from here). The update cannot be cancelled and takes several minutes; do not switch the watch off. Everything on the watch was erased by the reset already; this installs the new firmware.") },
        confirmButton = { TextButton({ s = 2; typed = "" }) { Text("Continue") } }, dismissButton = { TextButton({ s = 0 }) { Text("Cancel") } })
    if (s == 2) AlertDialog({ s = 0 }, title = { Text("Type FLASH to confirm") }, text = { OutlinedTextField(typed, { typed = it }, singleLine = true) },
        confirmButton = { TextButton({ s = 0; OpService.run(ctx) { Ops.flash(ctx, addr, path, true, true) } }, enabled = typed.trim() == "FLASH" && phoneBattery(ctx) >= 30) { Text("Flash") } },
        dismissButton = { TextButton({ s = 0 }) { Text("Cancel") } })
    val status by Ops.status.collectAsState()
    return status.startsWith("Flash: done")
}

@Composable
private fun StepDone(patches: Boolean, buildWithout: () -> Unit) {
    Text("Done when the watch is back. Then:", style = MaterialTheme.typography.titleSmall)
    Text("• Open the app list on the watch: World Clock is now \"Application Hub\".\n• Pair the watch with the phone again in Galaxy Wearable if you want Samsung's app (close it before using this one).\n• Go to the Apps tab to install apps.", style = MaterialTheme.typography.bodyMedium)
    if (patches) {
        HorizontalDivider()
        Text("Closing the door (optional)", style = MaterialTheme.typography.titleSmall)
        Text("The Bluetooth patches leave the watch's serial service open to anyone in range. If you do not need to install more apps, build the package again without them (step 4, switch off) and install it. " +
            "Then installing apps from the phone needs another factory reset.", style = MaterialTheme.typography.bodySmall)
        OutlinedButton(buildWithout) { Text("Back to the options") }
    }
}
