package dev.fit3.toolkit

import android.content.Context
import android.content.Intent
import android.net.Uri
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.text.selection.SelectionContainer
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontFamily
import androidx.compose.ui.unit.dp
import java.io.File

/** Tools for working on the toolkit itself. Folded away, one tap each. */
@Composable
fun Debug(addr: String, setAddr: (String) -> Unit, ok: Boolean, busy: Boolean) {
    Section(stringResource(R.string.dbg_connection), expanded = true) { Connection(addr, setAddr) }
    Section(stringResource(R.string.dbg_updates), expanded = true) { Updates() }
    Section(stringResource(R.string.dbg_firmware)) { Firmware(addr, ok, busy) }
    Section(stringResource(R.string.dbg_pull)) { Pull(addr, ok, busy) }
    Section(stringResource(R.string.dbg_log), expanded = true) { LogView() }
}

@Composable
private fun Connection(addr: String, set: (String) -> Unit) {
    DevicePicker(addr, set)
    OutlinedTextField(addr, set, label = { Text(stringResource(R.string.dbg_address)) }, placeholder = { Text("AA:BB:CC:DD:EE:FF") }, textStyle = MaterialTheme.typography.bodyLarge.copy(fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace), maxLines = 2,          // wraps instead of cutting the address off at a large font
        modifier = Modifier.fillMaxWidth(), isError = addr.isNotEmpty() && !ADDR_RE.matches(addr),
        supportingText = { Text(stringResource(R.string.dbg_address_hint)) })
    Text(stringResource(R.string.dbg_one_client), style = MaterialTheme.typography.bodySmall, color = muted)
}

@Composable
private fun Updates() {
    val ctx = LocalContext.current; val st by Updater.state.collectAsState()
    val p = remember { ctx.getSharedPreferences("fit3", Context.MODE_PRIVATE) }; var auto by remember { mutableStateOf(p.getBoolean("autoupdate", false)) }
    Text(stringResource(R.string.upd_body), style = MaterialTheme.typography.bodyMedium)
    Text(stringResource(R.string.upd_installed, Updater.installedVersion(ctx)), style = MaterialTheme.typography.bodySmall, color = muted)
    fun mb(n: Long) = "%.1f".format(n / 1048576.0)
    when (val s = st) {
        is UpState.Checking -> Text(stringResource(R.string.upd_checking), style = MaterialTheme.typography.bodyMedium)
        is UpState.NoRelease -> Notice(Tone.Info, stringResource(R.string.upd_none))
        is UpState.Current -> Notice(Tone.Good, stringResource(R.string.upd_current, s.version))
        is UpState.Failed -> Notice(Tone.Warn, stringResource(R.string.upd_failed, s.message))
        is UpState.Available -> Notice(Tone.Info, stringResource(R.string.upd_available, s.info.version)) {
            if (s.info.notes.isNotBlank()) Text(s.info.notes.take(600), style = MaterialTheme.typography.bodySmall)
            PrimaryButton({ Updater.download(ctx, s.info) }) { Text(stringResource(R.string.upd_download, mb(s.info.size))) }
        }
        is UpState.Downloading -> { Text(stringResource(R.string.upd_downloading, mb(s.done)), style = MaterialTheme.typography.bodyMedium); LinearProgressIndicator(progress = { if (s.info.size > 0) (s.done.toFloat() / s.info.size).coerceIn(0f, 1f) else 0f }, Modifier.fillMaxWidth()) }
        is UpState.Ready -> Notice(Tone.Good, stringResource(R.string.upd_ready, s.info.version)) {
            PrimaryButton({ Updater.install(ctx, s.file) }) { Text(stringResource(R.string.upd_install)) }
            Text(stringResource(R.string.upd_allow), style = MaterialTheme.typography.bodySmall)
        }
        else -> {}
    }
    SecondaryButton({ Updater.check(ctx) }, enabled = st !is UpState.Checking && st !is UpState.Downloading) { Text(stringResource(R.string.upd_check)) }
    SwitchRow(stringResource(R.string.upd_auto), auto, { auto = it; p.edit().putBoolean("autoupdate", it).apply() }, stringResource(R.string.upd_auto_caption))
}

@Composable
private fun Firmware(addr: String, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current
    var path by rememberSaveable { mutableStateOf<String?>(null) }; var info by remember { mutableStateOf<Pair<Boolean, String>?>(null) }
    var step by rememberSaveable { mutableIntStateOf(0) }
    val refused = stringResource(R.string.dbg_refused_default)
    fun check(f: File) { try { info = true to Ops.checkPackage(ctx, f.path); path = f.path } catch (e: Exception) { info = false to (e.message ?: refused); path = null } }
    val pick = rememberLauncherForActivityResult(ActivityResultContracts.OpenDocument()) { uri: Uri? ->
        uri ?: return@rememberLauncherForActivityResult
        val f = File(ctx.cacheDir, "package.bin"); ctx.contentResolver.openInputStream(uri)!!.use { i -> f.outputStream().use { i.copyTo(it) } }
        check(f)
    }
    Text(stringResource(R.string.dbg_fw_body), style = MaterialTheme.typography.bodyMedium)
    SecondaryButton({ pick.launch(arrayOf("*/*")) }, enabled = !busy) { Text(stringResource(R.string.dbg_fw_choose)) }
    val built by Ops.built.collectAsState()
    if (built != null) SecondaryButton({ check(Ops.packageFile(ctx)) }, enabled = !busy) { Text(stringResource(R.string.dbg_fw_use_built)) }
    info?.let { (good, text) -> if (good) Notice(Tone.Good, stringResource(R.string.dbg_fw_passed)) { Text(text, style = MaterialTheme.typography.labelSmall) } else Notice(Tone.Warn, stringResource(R.string.dbg_fw_refused)) { Text(text, style = MaterialTheme.typography.bodySmall) } }
    val p = path
    if (p != null) {
        TonalButton({ OpService.run(ctx) { Ops.flash(ctx, addr, p, true, false) } }, enabled = ok && !busy) { Text(stringResource(R.string.dbg_fw_upload)) }
        Text(stringResource(R.string.dbg_fw_installs_nothing), style = MaterialTheme.typography.bodySmall, color = muted)
        DangerButton({ step = 1 }, enabled = ok && !busy) { Text(stringResource(R.string.dbg_fw_start)) }
        if (!ok) Why(R.string.gate_watch)
    }
    Text(stringResource(R.string.dbg_fw_interrupted), style = MaterialTheme.typography.bodySmall, color = muted)
    FlashConfirm(step, { step = it }, compareFirst = true) { OpService.run(ctx) { Ops.flash(ctx, addr, p!!, true, true) } }
}

private val PULL_OK = Regex("/nand/system/(font|image)/[^/]+")

@Composable
private fun Pull(addr: String, ok: Boolean, busy: Boolean) {
    val ctx = LocalContext.current; var path by rememberSaveable { mutableStateOf("") }; val valid = PULL_OK.matches(path.trim())
    Text(stringResource(R.string.dbg_pull_body), style = MaterialTheme.typography.bodyMedium)
    OutlinedTextField(path, { path = it }, singleLine = true, modifier = Modifier.fillMaxWidth(), label = { Text(stringResource(R.string.dbg_pull_file)) }, placeholder = { Text("/nand/system/image/…") },
        isError = path.isNotBlank() && !valid, supportingText = { Text(stringResource(if (path.isNotBlank() && !valid) R.string.dbg_pull_invalid else R.string.dbg_pull_hint)) })
    Text(stringResource(R.string.dbg_pull_examples), style = MaterialTheme.typography.labelLarge, color = muted)
    listOf("/nand/system/image/app_worldclock.res", "/nand/system/font/FONT_ROBOTO_22_GBK_en.bin").forEach { p -> TextButton({ path = p }, Modifier.heightIn(min = 48.dp)) { Text(p.substringAfterLast('/')) } }
    PrimaryButton({ OpService.run(ctx) { Ops.pull(ctx, addr, listOf(path.trim())) } }, enabled = ok && valid && !busy) { Text(stringResource(R.string.dbg_pull_go)) }
    if (!ok) Why(R.string.gate_watch) else if (!valid) Why(R.string.dbg_pull_need)
    SelectionContainer { Text(stringResource(R.string.dbg_pull_saved, ctx.getExternalFilesDir("pulled").toString()), style = MaterialTheme.typography.bodySmall, color = muted) }
}

/** the newest lines only: thousands of lines as one Text made the whole tab heavy; "Share" still sends every line */
private const val SHOWN = 200

@Composable
private fun LogView() {
    val ctx = LocalContext.current; val lines by Ops.log.collectAsState()
    val shareTitle = stringResource(R.string.dbg_log_share)
    Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
        SecondaryButton({ ctx.startActivity(Intent.createChooser(Intent(Intent.ACTION_SEND).setType("text/plain").putExtra(Intent.EXTRA_TEXT, lines.joinToString("\n")), shareTitle)) }, Modifier.weight(1f), enabled = lines.isNotEmpty()) { Text(stringResource(R.string.dbg_log_share)) }
        SecondaryButton({ Ops.log.value = emptyList() }, Modifier.weight(1f), enabled = lines.isNotEmpty()) { Text(stringResource(R.string.dbg_log_clear)) }
    }
    if (lines.isEmpty()) Text(stringResource(R.string.dbg_log_empty), style = MaterialTheme.typography.bodySmall, color = muted)
    else {
        val shown = lines.takeLast(SHOWN); val list = rememberLazyListState()
        LaunchedEffect(lines.size) { list.scrollToItem(shown.lastIndex) }          // the log follows the newest line
        if (lines.size > shown.size) Text(stringResource(R.string.dbg_log_older, lines.size - shown.size), style = MaterialTheme.typography.bodySmall, color = muted)
        Surface(shape = MaterialTheme.shapes.small, color = MaterialTheme.colorScheme.surfaceContainerHighest) {
            LazyColumn(Modifier.fillMaxWidth().heightIn(max = 320.dp), list, contentPadding = PaddingValues(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                items(shown) { Text(it, style = MaterialTheme.typography.labelSmall, fontFamily = FontFamily.Monospace) }
            }
        }
    }
    SelectionContainer { Text(stringResource(R.string.dbg_log_where, ctx.getExternalFilesDir("logs").toString()), style = MaterialTheme.typography.bodySmall, color = muted) }
}
