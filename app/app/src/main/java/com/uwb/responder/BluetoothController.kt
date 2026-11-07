package com.uwb.responder

import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothSocket
import java.io.InputStream
import java.io.OutputStream
import java.util.UUID
import java.util.concurrent.LinkedBlockingQueue

/**
 * Classic Bluetooth SPP (RFCOMM) connection to the responder board.
 *
 * On Android there is no "COM port" split: a single [BluetoothSocket] carries
 * both directions, so the Windows incoming/outgoing two-port problem does not
 * apply. The reader thread parses raw UCI frames from the device (4-byte
 * header + payload, no 0x01 prefix) and feeds responses / retry requests into
 * [rspQueue] and [retrySignalQueue] for the PnP sequence.
 */
class BluetoothController(
    private val onLog: (String) -> Unit,
    private val onStateChange: (State) -> Unit
) {

    enum class State { IDLE, CONNECTING, CONNECTED, DISCONNECTED }

    companion object {
        /** Standard SPP (Serial Port Profile) service UUID. */
        val SPP_UUID: UUID = UUID.fromString("00001101-0000-1000-8000-00805F9B34FB")

        // UCI message-type nibble: responses are 0x4x, notifications 0x6x.
        const val MT_RSP_MASK = 0xF0
        const val MT_RSP = 0x40

        // SESSION_STATUS_NTF group/opcode and the session states we care about.
        const val NTF_SESSION_STATUS_HI = 0x61
        const val NTF_SESSION_STATUS_LO = 0x02
        const val SESSION_STATE_IDLE = 0x03

        // CORE_GENERIC_ERROR_NTF (0x60/0x07); reason 0x0A = "retry this command".
        const val NTF_GENERIC_ERROR_HI = 0x60
        const val NTF_GENERIC_ERROR_LO = 0x07
        const val RETRY_REASON = 0x0A
    }

    private val adapter: BluetoothAdapter? = BluetoothAdapter.getDefaultAdapter()

    private var socket: BluetoothSocket? = null
    @Volatile private var output: OutputStream? = null
    @Volatile private var input: InputStream? = null
    @Volatile private var running = false

    /** Incoming responses (one per command), consumed by the PnP sequence. */
    val rspQueue: LinkedBlockingQueue<ByteArray> = LinkedBlockingQueue()

    /**
     * Signalled when the device answers with CORE_GENERIC_ERROR "retry": the
     * same command must be resent right away. The desktop script does exactly
     * this when it sees 60 07 00 01 0A.
     */
    val retrySignalQueue: LinkedBlockingQueue<Unit> = LinkedBlockingQueue()

    /** Last SESSION_STATUS_NTF session state, or -1 before it is first seen. */
    @Volatile var sessionState: Int = -1

    val isSupported: Boolean get() = adapter != null

    fun isConnected(): Boolean = running

    @SuppressLint("MissingPermission")
    fun connect(device: BluetoothDevice) {
        if (running) return
        Thread {
            onStateChange(State.CONNECTING)
            onLog("Connecting to ${device.name ?: device.address} ...")
            try {
                adapter?.cancelDiscovery()
                val s = device.createRfcommSocketToServiceRecord(SPP_UUID)
                s.connect()
                socket = s
                output = s.outputStream
                input = s.inputStream
                running = true
                onStateChange(State.CONNECTED)
                onLog("Connected (RFCOMM SPP).")
                readerLoop()
            } catch (e: Exception) {
                onLog("(!) connect failed: ${e.message}")
                closeQuietly()
                onStateChange(State.DISCONNECTED)
            }
        }.start()
    }

    fun disconnect() {
        if (!running && socket == null) return
        running = false
        closeQuietly()
        onLog("Disconnected.")
        onStateChange(State.DISCONNECTED)
    }

    private fun closeQuietly() {
        try { socket?.close() } catch (_: Exception) {}
        socket = null
        output = null
        input = null
        rspQueue.clear()
        retrySignalQueue.clear()
    }

    /** Write one framed UCI command (`0x01` + 2-byte length + frame). */
    fun write(command: ByteArray): Boolean {
        val out = output ?: return false
        return try {
            val frame = ByteArray(command.size + 3)
            frame[0] = 0x01
            frame[1] = ((command.size shr 8) and 0xFF).toByte()
            frame[2] = (command.size and 0xFF).toByte()
            System.arraycopy(command, 0, frame, 3, command.size)
            out.write(frame)
            out.flush()
            true
        } catch (e: Exception) {
            onLog("(!) write failed: ${e.message}")
            false
        }
    }

    /** Blocking read of exactly [len] bytes, or null on EOF/error. */
    private fun readExactly(len: Int): ByteArray? {
        val ins = input ?: return null
        val buf = ByteArray(len)
        var off = 0
        return try {
            while (off < len) {
                val n = ins.read(buf, off, len - off)
                if (n < 0) return null
                off += n
            }
            buf
        } catch (_: Exception) {
            null
        }
    }

    private fun readerLoop() {
        onLog("Reader started.")
        while (running) {
            val header = readExactly(4) ?: break
            val h = IntArray(4) { header[it].toInt() and 0xFF }

            var len = h[3]
            if ((h[1] and 0x80) != 0) {
                // Extended-length UCI frame.
                len = (h[3] shl 8) or h[2]
            }
            val payload = readExactly(len) ?: break

            val frame = ByteArray(header.size + payload.size)
            System.arraycopy(header, 0, frame, 0, header.size)
            System.arraycopy(payload, 0, frame, header.size, payload.size)

            handleFrame(frame)
        }
        onLog("Reader stopped.")
        running = false
        closeQuietly()
        onStateChange(State.DISCONNECTED)
    }

    private fun handleFrame(frame: ByteArray) {
        onLog("<= ${frame.toHexString()}")
        val h0 = frame[0].toInt() and 0xFF
        val h1 = frame[1].toInt() and 0xFF

        when {
            (h0 and MT_RSP_MASK) == MT_RSP -> {
                // A response to the last command.
                rspQueue.offer(frame)
            }
            h0 == NTF_SESSION_STATUS_HI && h1 == NTF_SESSION_STATUS_LO && frame.size >= 9 -> {
                // SESSION_STATUS_NTF: header(4) + payload; payload[4] is the state.
                sessionState = frame[8].toInt() and 0xFF
                onLog("-- session state -> 0x${"%02X".format(sessionState)}")
            }
            h0 == NTF_GENERIC_ERROR_HI && h1 == NTF_GENERIC_ERROR_LO && frame.size >= 5 -> {
                // CORE_GENERIC_ERROR_NTF: reason 0x0A asks for an immediate resend.
                val reason = frame[4].toInt() and 0xFF
                if (reason == RETRY_REASON) {
                    retrySignalQueue.offer(Unit)
                    onLog("-- device requested a retry")
                }
            }
        }
        // Other notifications are only logged above.
    }
}

/** Space-separated uppercase hex, e.g. "2E 00 00 02 73 04". */
fun ByteArray.toHexString(): String =
    joinToString(" ") { "%02X".format(it.toInt() and 0xFF) }
