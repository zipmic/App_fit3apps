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
import androidx.activity.enableEdgeToEdge
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.ui.Alignment
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.semantics.heading
import androidx.compose.ui.semantics.semantics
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
        enableEdgeToEdge()
        setContent { Fit3Theme { Surface(color = MaterialTheme.colorScheme.background) { App() } } }
    }
}

private fun prefs(c: Context) = c.getSharedPreferences("fit3", Context.MODE_PRIVATE)          // the watch's address stays here, on this phone only

/** On a tablet or a phone on its side the text stays in a column this wide instead of running along the whole screen */
private val MAX_WIDTH = 640.dp

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun App() {
    val ctx = LocalContext.current
    var tab by rememberSaveable { mutableIntStateOf(0) }
    var picking by rememberSaveable { mutableStateOf(false) }
    var addr by remember { mutableStateOf(prefs(ctx).getString("addr", "") ?: "") }
    val tabs = listOf(R.string.tab_setup, R.string.tab_apps, R.string.tab_debug)
    val busy by Ops.busy.collectAsState(); val state by Ops.state.collectAsState(); val prog by Ops.progress.collectAsState()
    val ok = ADDR_RE.matches(addr); val setAddr = { a: String -> addr = a; prefs(ctx).edit().putString("addr", a).apply() }
    Column(Modifier.fillMaxSize().systemBarsPadding().imePadding()) {          // imePadding: the keyboard lifts the page, so a field being typed in is never under it
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(stringResource(R.string.app_title), Modifier.weight(1f).semantics { heading() }, style = MaterialTheme.typography.titleMedium)
            WatchPill(addr, setAddr) { picking = true }
        }
        PrimaryTabRow(selectedTabIndex = tab) { tabs.forEachIndexed { i, t -> Tab(tab == i, { tab = i }, Modifier.heightIn(min = 48.dp), text = { Text(stringResource(t), style = MaterialTheme.typography.labelLarge, maxLines = 1) }) } }
        Box(Modifier.weight(1f).fillMaxWidth(), contentAlignment = Alignment.TopCenter) {
            Column(Modifier.widthIn(max = MAX_WIDTH).fillMaxSize()) {
                if (state is OpState.Running || state is OpState.Failed) Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    StatusCard(state, prog, onDismiss = { Ops.state.value = OpState.Idle }, onDetails = { tab = 2 })
                }
                if (tab == 0) Setup(addr, setAddr, ok, busy)          // the wizard has its own scrolling area and a bar of buttons below it
                else Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
                    when (tab) {
                        1 -> Apps(addr, setAddr, ok, busy) { picking = true }
                        else -> Debug(addr, setAddr, ok, busy)
                    }
                }
            }
        }
    }
    if (picking) DevicePickerDialog(addr, setAddr) { picking = false }
}
