package com.uwb.responder

import java.util.concurrent.TimeUnit

/**
 * Runs the responder PnP configuration over an established RFCOMM connection.
 *
 * Mirrors the desktop script's write loop: one command at a time, and a
 * CORE_GENERIC_ERROR "retry" notification (0x60/0x07 reason 0x0A) makes the
 * same command go out again immediately instead of waiting for a timeout.
 * RANGE_START is held until the session reports the idle state.
 */
class ResponderConfig(
    private val controller: BluetoothController,
    private val onLog: (String) -> Unit,
    private val onFinished: (Boolean) -> Unit
) {

    companion object {
        const val COMMAND_TIMEOUT_MS = 2000L
        const val MAX_RETRIES = 3
        /** Cap on device-requested immediate resends so a stuck board cannot loop forever. */
        const val MAX_DEVICE_RETRIES = 8
        const val POLL_MS = 10L
        const val SESSION_IDLE_TIMEOUT_MS = 8000L
    }

    private fun isRangeStart(cmd: UciCommands.UciCommand): Boolean {
        val b = cmd.bytes
        return b.size >= 2 && (b[0].toInt() and 0xFF) == 0x22 && (b[1].toInt() and 0xFF) == 0x00
    }

    fun run() {
        var ok = false
        try {
            onLog("=== Responder PnP start ===")
            for (cmd in UciCommands.responderSequence()) {
                if (isRangeStart(cmd)) {
                    onLog("Waiting for session state IDLE before RANGE_START ...")
                    if (!waitForSessionIdle(SESSION_IDLE_TIMEOUT_MS)) {
                        onLog("(!) timeout waiting for session idle")
                        return
                    }
                }
                if (!sendCommand(cmd)) {
                    onLog("(!) command failed: ${cmd.name}")
                    return
                }
            }
            ok = true
            onLog("=== Responder PnP done - ranging started ===")
        } finally {
            onFinished(ok)
        }
    }

    private fun sendCommand(cmd: UciCommands.UciCommand): Boolean {
        var timeoutAttempts = 0
        var deviceRetries = 0
        while (timeoutAttempts < MAX_RETRIES && deviceRetries < MAX_DEVICE_RETRIES) {
            // Drop anything left over from the previous send before writing.
            controller.rspQueue.clear()
            controller.retrySignalQueue.clear()

            onLog("=> ${cmd.bytes.toHexString()}  (${cmd.name})")
            if (!controller.write(cmd.bytes)) {
                onLog("(!) write failed for ${cmd.name}")
                return false
            }

            val deadline = System.currentTimeMillis() + COMMAND_TIMEOUT_MS
            var retryRequested = false
            while (System.currentTimeMillis() < deadline) {
                val rsp = controller.rspQueue.poll(POLL_MS, TimeUnit.MILLISECONDS)
                if (rsp != null) {
                    return true
                }
                if (controller.retrySignalQueue.poll() != null) {
                    retryRequested = true
                    break
                }
            }

            if (retryRequested) {
                // The board is still busy: resend at once (like the desktop
                // script) instead of burning the whole timeout.
                deviceRetries++
                onLog("-- retry requested by device ($deviceRetries/$MAX_DEVICE_RETRIES)")
                continue
            }

            timeoutAttempts++
            onLog("(!) no response for ${cmd.name} (attempt $timeoutAttempts/$MAX_RETRIES)")
        }
        return false
    }

    private fun waitForSessionIdle(timeoutMs: Long): Boolean {
        val deadline = System.currentTimeMillis() + timeoutMs
        while (System.currentTimeMillis() < deadline) {
            if (controller.sessionState == BluetoothController.SESSION_STATE_IDLE) {
                return true
            }
            Thread.sleep(50)
        }
        return controller.sessionState == BluetoothController.SESSION_STATE_IDLE
    }
}
