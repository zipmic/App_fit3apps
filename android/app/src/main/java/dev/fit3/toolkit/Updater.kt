package dev.fit3.toolkit

import android.content.Context
import android.content.Intent
import android.net.Uri
import android.provider.Settings
import androidx.core.content.FileProvider
import kotlinx.coroutines.flow.MutableStateFlow
import org.json.JSONObject
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.security.MessageDigest

/** the newest published release: its version, the APK and the SHA-256 the release states for it */
data class UpdateInfo(val version: String, val apkUrl: String, val sha256: String, val size: Long, val notes: String)

sealed interface UpState {
    object Idle : UpState
    object Checking : UpState
    object NoRelease : UpState
    data class Current(val version: String) : UpState
    data class Available(val info: UpdateInfo) : UpState
    data class Downloading(val info: UpdateInfo, val done: Long) : UpState
    data class Ready(val info: UpdateInfo, val file: File) : UpState
    data class Failed(val message: String) : UpState
}

/**
 * Updates from the project's GitHub Releases. Nothing is contacted unless the user pressed "Check" or switched on the check at start-up. The APK is checked against the SHA-256 of the release and then handed to
 * Android's installer, which refuses it unless it is signed with the same key as the installed app, so a wrong file cannot replace the app.
 */
object Updater {
    const val REPO = "yksen/fit3-toolkit"
    val state = MutableStateFlow<UpState>(UpState.Idle)
    @Volatile private var startupDone = false

    fun installedVersion(ctx: Context): String = ctx.packageManager.getPackageInfo(ctx.packageName, 0).versionName ?: "0"

    /** "v1.2.3" and "1.2.3-rc1" -> [1, 2, 3]; a part that is not a number counts as 0 */
    internal fun parts(v: String) = v.trim().removePrefix("v").substringBefore('-').substringBefore('+').split('.').map { it.toIntOrNull() ?: 0 }
    internal fun isNewer(latest: String, installed: String): Boolean {
        val a = parts(latest); val b = parts(installed)
        for (i in 0 until maxOf(a.size, b.size)) { val x = a.getOrElse(i) { 0 }; val y = b.getOrElse(i) { 0 }; if (x != y) return x > y }
        return false
    }

    /** the release JSON of GitHub's API; null when it has no APK or no checksum we can trust */
    internal fun parse(json: String): UpdateInfo? {
        val r = JSONObject(json); val assets = r.optJSONArray("assets") ?: return null
        for (i in 0 until assets.length()) {
            val a = assets.getJSONObject(i); if (!a.getString("name").endsWith(".apk")) continue
            val sha = a.optString("digest").removePrefix("sha256:").takeIf { SHA.matches(it) }
                ?: Regex("SHA-256:\\s*`?([0-9a-fA-F]{64})").find(r.optString("body"))?.groupValues?.get(1)
                ?: return null
            return UpdateInfo(r.getString("tag_name").removePrefix("v"), a.getString("browser_download_url"), sha.lowercase(), a.optLong("size"), r.optString("body"))
        }
        return null
    }
    private val SHA = Regex("[0-9a-f]{64}")

    private fun open(url: String): HttpURLConnection {
        val c = URL(url).openConnection() as HttpURLConnection
        c.connectTimeout = 20000; c.readTimeout = 30000; c.setRequestProperty("User-Agent", "fit3-toolkit-app"); c.setRequestProperty("Accept", "application/vnd.github+json")
        return c
    }

    /** one check; `quiet`: at start-up, so "up to date" and errors leave no trace */
    fun check(ctx: Context, quiet: Boolean = false) {
        if (state.value is UpState.Checking || state.value is UpState.Downloading) return
        state.value = UpState.Checking
        val app = ctx.applicationContext
        Thread {
            state.value = try {
                val c = open("https://api.github.com/repos/$REPO/releases/latest")
                when (c.responseCode) {
                    404 -> if (quiet) UpState.Idle else UpState.NoRelease
                    200 -> {
                        val info = parse(c.inputStream.bufferedReader().readText())
                        val now = installedVersion(app)
                        when { info == null -> if (quiet) UpState.Idle else UpState.Failed(app.getString(R.string.upd_no_apk)); isNewer(info.version, now) -> UpState.Available(info); quiet -> UpState.Idle; else -> UpState.Current(now) }
                    }
                    else -> if (quiet) UpState.Idle else UpState.Failed(app.getString(R.string.err_server, c.responseCode))
                }
            } catch (e: Exception) { if (quiet) UpState.Idle else UpState.Failed(e.message ?: e.javaClass.simpleName) }
        }.start()
    }

    /** once per run of the app, and only when the user switched it on */
    fun checkAtStart(ctx: Context) { if (!startupDone) { startupDone = true; check(ctx, quiet = true) } }

    fun download(ctx: Context, info: UpdateInfo) {
        if (state.value is UpState.Downloading) return
        state.value = UpState.Downloading(info, 0)
        val dir = File(ctx.cacheDir, "update").apply { deleteRecursively(); mkdirs() }
        Thread {
            state.value = try {
                val f = File(dir, "fit3-toolkit.apk"); val md = MessageDigest.getInstance("SHA-256"); var n = 0L
                val c = open(info.apkUrl); if (c.responseCode != 200) throw IllegalStateException(ctx.getString(R.string.err_server, c.responseCode))
                c.inputStream.use { i -> f.outputStream().use { o -> val b = ByteArray(1 shl 16); while (true) { val k = i.read(b); if (k < 0) break; o.write(b, 0, k); md.update(b, 0, k); n += k; state.value = UpState.Downloading(info, n) } } }
                if (md.digest().joinToString("") { "%02x".format(it) } != info.sha256) { f.delete(); throw IllegalStateException(ctx.getString(R.string.upd_bad_sha)) }
                UpState.Ready(info, f)
            } catch (e: Exception) { dir.deleteRecursively(); UpState.Failed(e.message ?: e.javaClass.simpleName) }
        }.start()
    }

    /** hands the checked file to Android's installer; the first time the user is sent to the setting that lets this app install */
    fun install(ctx: Context, f: File) {
        if (!ctx.packageManager.canRequestPackageInstalls()) {
            ctx.startActivity(Intent(Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES, Uri.parse("package:${ctx.packageName}")).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)); return
        }
        val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.update", f)
        ctx.startActivity(Intent(Intent.ACTION_VIEW).setDataAndType(uri, "application/vnd.android.package-archive").addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION or Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}
