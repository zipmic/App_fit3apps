package dev.fit3.toolkit

import android.app.*
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.IBinder
import android.os.PowerManager

/**
 * Runs one operation from Ops.pending in the foreground with a wake lock: a flash session that the system kills half-way leaves the watch refusing writes until it is restarted.
 */
class OpService : Service() {
    override fun onBind(i: Intent?): IBinder? = null

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val nm = getSystemService(NotificationManager::class.java)
        nm.createNotificationChannel(NotificationChannel("ops", getString(R.string.notif_channel), NotificationManager.IMPORTANCE_LOW))
        val n = Notification.Builder(this, "ops").setContentTitle(getString(R.string.app_title)).setContentText(getString(R.string.notif_text))
            .setSmallIcon(android.R.drawable.stat_sys_data_bluetooth).setOngoing(true).build()
        startForeground(1, n, ServiceInfo.FOREGROUND_SERVICE_TYPE_CONNECTED_DEVICE)
        val job = Ops.pending; Ops.pending = null
        val wl = getSystemService(PowerManager::class.java).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "fit3:op").apply { acquire(3 * 60 * 60 * 1000L) }
        Thread {
            try { job?.invoke() } finally { if (wl.isHeld) wl.release(); stopForeground(STOP_FOREGROUND_REMOVE); stopSelf(startId) }
        }.start()
        return START_NOT_STICKY
    }

    companion object {
        /** starts `job` in the service; the UI observes Ops.busy / Ops.log / Ops.progress */
        fun run(ctx: Context, job: () -> Unit) {
            if (Ops.busy.value) return
            Ops.busy.value = true; Ops.pending = job
            ctx.startForegroundService(Intent(ctx, OpService::class.java))
        }
    }
}
