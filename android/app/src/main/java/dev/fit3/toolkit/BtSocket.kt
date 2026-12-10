package dev.fit3.toolkit

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothSocket
import java.io.IOException
import java.util.UUID
import java.util.concurrent.LinkedBlockingQueue
import java.util.concurrent.TimeUnit

/** Hands the Python side fresh unconnected sockets (f3_android.py: adapter.newSocket()). */
class BtAdapter(private val adapter: BluetoothAdapter) {
    fun newSocket() = BtSocket(adapter)
}

/**
 * One RFCOMM connection to the watch. BluetoothSocket has no read timeout, so a reader thread feeds a queue and [read] waits on it.
 * Python sees: connect(addr, channel), write(bytes), read(max, timeoutMs) -> bytes | None (timeout) | empty (closed), close().
 */
@SuppressLint("MissingPermission")   // BLUETOOTH_CONNECT is requested by MainActivity before any operation
class BtSocket(private val adapter: BluetoothAdapter) {
    private var sock: BluetoothSocket? = null
    private val chunks = LinkedBlockingQueue<ByteArray>()
    private var left: ByteArray? = null
    private var closed = false

    @Throws(IOException::class)
    fun connect(addr: String, channel: Int) {
        try { adapter.cancelDiscovery() } catch (_: SecurityException) {}   // needs BLUETOOTH_SCAN on Android 12+, which the app does not request: it never scans
        val dev = adapter.getRemoteDevice(addr)
        val s = try {
            dev.createInsecureRfcommSocketToServiceRecord(SPP).also { it.connect() }
        } catch (e: IOException) {
            // the watch does not advertise the service to everyone: go straight to the channel the toolkit knows (29)
            @Suppress("DiscouragedPrivateApi")
            val m = dev.javaClass.getMethod("createRfcommSocket", Int::class.javaPrimitiveType)
            (m.invoke(dev, channel) as BluetoothSocket).also { it.connect() }
        }
        sock = s
        Thread {
            val buf = ByteArray(8192); val inp = s.inputStream
            try { while (true) { val n = inp.read(buf); if (n < 0) break; chunks.put(buf.copyOf(n)) } } catch (_: IOException) {}
            chunks.put(EOF)
        }.apply { isDaemon = true; start() }
    }

    @Throws(IOException::class)
    fun write(data: ByteArray) { val o = sock?.outputStream ?: throw IOException("not connected"); o.write(data); o.flush() }

    fun read(max: Int, timeoutMs: Int): ByteArray? {
        if (closed) return ByteArray(0)
        var c = left ?: (chunks.poll(timeoutMs.toLong(), TimeUnit.MILLISECONDS) ?: return null)
        if (c === EOF) { closed = true; return ByteArray(0) }
        left = null
        if (c.size > max) { left = c.copyOfRange(max, c.size); c = c.copyOf(max) }
        return c
    }

    fun close() { try { sock?.close() } catch (_: IOException) {} }

    companion object {
        val SPP: UUID = UUID.fromString("db764ac8-4b08-7f25-aafe-59d03c27bae3")
        private val EOF = ByteArray(0)
    }
}
