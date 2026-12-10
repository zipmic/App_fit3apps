package dev.fit3.toolkit

import android.content.Context
import android.bluetooth.BluetoothManager
import com.chaquo.python.PyObject
import com.chaquo.python.Python
import com.chaquo.python.android.AndroidPlatform
import kotlinx.coroutines.flow.MutableStateFlow

/** What Python reports to: log lines and progress. Public methods because Python calls them by name. */
class Sink {
    fun line(m: String) { Ops.log.value = (Ops.log.value + m).takeLast(2000) }
    fun progress(label: String, done: Long, total: Long) { Ops.progress.value = Triple(label, done, total) }
}

/** Every operation of the app is a call into f3_android.py (the toolkit's own library code); this is the only place that knows the module's names. */
object Ops {
    val log = MutableStateFlow<List<String>>(emptyList())
    val progress = MutableStateFlow<Triple<String, Long, Long>?>(null)
    val busy = MutableStateFlow(false)
    val slots = MutableStateFlow<List<String>>(emptyList())
    val status = MutableStateFlow("")
    @Volatile var pending: (() -> Unit)? = null     // set by the UI, run once by OpService (a foreground service, so the system keeps the process alive)
    private val sink = Sink()

    private fun mod(ctx: Context): PyObject {
        if (!Python.isStarted()) Python.start(AndroidPlatform(ctx.applicationContext))
        return Python.getInstance().getModule("f3_android")
    }
    private fun logDir(ctx: Context) = ctx.getExternalFilesDir("logs")!!.apply { mkdirs() }.absolutePath
    private fun adapter(ctx: Context): BtAdapter {
        val bm = ctx.getSystemService(Context.BLUETOOTH_SERVICE) as BluetoothManager
        return BtAdapter(bm.adapter ?: throw IllegalStateException("this phone has no Bluetooth"))
    }

    /** runs `fn` and turns any failure (Python's f3_link.Error included) into a status line */
    fun guard(what: String, fn: () -> Unit) {
        busy.value = true; progress.value = null; status.value = "$what…"
        try { fn(); status.value = "$what: done" } catch (e: Exception) { sink.line("ERROR: ${e.message}"); status.value = "$what failed: ${e.message?.lineSequence()?.firstOrNull()?.take(300)}" } finally { busy.value = false }
    }

    fun listSlots(ctx: Context, addr: String) = guard("List apps") { slots.value = mod(ctx).callAttr("list_slots", addr, adapter(ctx), sink, logDir(ctx)).asList().map { it.toString() } }
    fun install(ctx: Context, addr: String, data: ByteArray, label: String, slot: Int, force: Boolean) =
        guard("Install") { mod(ctx).callAttr("install", addr, adapter(ctx), data, label, slot, force, sink, logDir(ctx)); listSlots(ctx, addr) }
    fun remove(ctx: Context, addr: String, slot: Int) = guard("Remove") { mod(ctx).callAttr("remove", addr, adapter(ctx), slot, sink, logDir(ctx)); listSlots(ctx, addr) }
    fun flash(ctx: Context, addr: String, path: String, verify: Boolean, start: Boolean) =
        guard(if (start) "Flash" else "Upload") { mod(ctx).callAttr("flash", addr, adapter(ctx), path, verify, start, sink, logDir(ctx)) }
    fun pull(ctx: Context, addr: String, paths: List<String>) =
        guard("Pull") { mod(ctx).callAttr("pull", addr, adapter(ctx), paths, ctx.getExternalFilesDir("pulled")!!.apply { mkdirs() }.absolutePath, sink, logDir(ctx)) }

    /** (name, image bytes, relocations) or throws with the reason the file is not an app for this firmware */
    fun checkF3x(ctx: Context, data: ByteArray): Triple<String, Int, Int> =
        mod(ctx).callAttr("check_f3x", data).asList().let { Triple(it[0].toString(), it[1].toInt(), it[2].toInt()) }
    fun checkPackage(ctx: Context, path: String): String = mod(ctx).callAttr("check_package", path).toString()
}
