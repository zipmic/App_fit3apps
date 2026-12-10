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
        enableEdgeToEdge()
        setContent { Fit3Theme { Surface(color = MaterialTheme.colorScheme.background) { App() } } }
    }
}

private fun prefs(c: Context) = c.getSharedPreferences("fit3", Context.MODE_PRIVATE)          // the watch's address stays here, on this phone only
private val ADDR_RE = Regex("([0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}")

@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun App() {
    val ctx = LocalContext.current
    var tab by remember { mutableIntStateOf(0) }
    var addr by remember { mutableStateOf(prefs(ctx).getString("addr", "") ?: "") }
    val tabs = listOf("Setup", "Apps", "Debug")
    val busy by Ops.busy.collectAsState(); val status by Ops.status.collectAsState(); val prog by Ops.progress.collectAsState()
    Column(Modifier.fillMaxSize().systemBarsPadding()) {
        PrimaryTabRow(selectedTabIndex = tab) { tabs.forEachIndexed { i, t -> Tab(tab == i, { tab = i }, Modifier.heightIn(min = 48.dp), text = { Text(t, style = MaterialTheme.typography.labelLarge) }) } }
        if (busy || status.isNotEmpty()) Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) { StatusCard(busy, status, prog) }
        val ok = ADDR_RE.matches(addr); val setAddr = { a: String -> addr = a; prefs(ctx).edit().putString("addr", a).apply() }
        if (tab == 0) Setup(addr, setAddr, ok, busy)          // the wizard has its own scrolling area and a bar of buttons below it
        else Column(Modifier.weight(1f).verticalScroll(rememberScrollState()).padding(16.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            when (tab) {
                1 -> Apps(addr, setAddr, ok, busy)
                else -> Debug(addr, setAddr, ok, busy)
            }
        }
    }
}
