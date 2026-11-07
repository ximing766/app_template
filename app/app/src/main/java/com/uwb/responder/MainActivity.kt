package com.uwb.responder

import android.Manifest
import android.bluetooth.BluetoothDevice
import android.content.pm.PackageManager
import android.graphics.Color
import android.os.Build
import android.os.Bundle
import android.view.View
import android.widget.Button
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat

/**
 * Responder-only Bluetooth PnP app.
 *
 * Top bar: scan Bluetooth + a small connection LED + trigger PnP. The rest of
 * the screen is the PnP interaction log; a Clear button sits at the bottom.
 */
class MainActivity : AppCompatActivity() {

    private lateinit var scanButton: Button
    private lateinit var pnpButton: Button
    private lateinit var clearButton: Button
    private lateinit var ledDot: TextView
    private lateinit var logView: TextView
    private lateinit var logScroll: ScrollView

    private lateinit var controller: BluetoothController
    private var selectedDevice: BluetoothDevice? = null

    private val logBuffer = StringBuilder()

    private val permissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
            if (missingPermissions().isEmpty()) {
                openScanDialog()
            } else {
                toast("Bluetooth permission denied")
            }
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        scanButton = findViewById(R.id.scan_button)
        pnpButton = findViewById(R.id.pnp_button)
        clearButton = findViewById(R.id.clear_button)
        ledDot = findViewById(R.id.led_dot)
        logView = findViewById(R.id.log_view)
        logScroll = findViewById(R.id.log_scroll)

        controller = BluetoothController(
            onLog = { log(it) },
            onStateChange = { state -> updateState(state) }
        )

        scanButton.setOnClickListener { onScanClicked() }
        pnpButton.setOnClickListener { onPnpClicked() }
        clearButton.setOnClickListener { clearLog() }

        updateState(BluetoothController.State.IDLE)
        log("Ready. Scan and select the responder, then press PnP.")
    }

    override fun onDestroy() {
        super.onDestroy()
        controller.disconnect()
    }

    private fun onScanClicked() {
        if (!controller.isSupported) {
            toast("Bluetooth is not supported on this device")
            return
        }
        val missing = missingPermissions()
        if (missing.isNotEmpty()) {
            permissionLauncher.launch(missing.toTypedArray())
        } else {
            openScanDialog()
        }
    }

    private fun onPnpClicked() {
        if (selectedDevice == null) {
            toast("Scan and select a device first")
            return
        }
        if (!controller.isConnected()) {
            toast("Not connected - select the device and wait for it to connect")
            return
        }
        pnpButton.isEnabled = false
        log("Starting responder PnP ...")
        Thread {
            ResponderConfig(controller, onLog = { log(it) }, onFinished = {
                runOnUiThread { pnpButton.isEnabled = true }
            }).run()
        }.start()
    }

    private fun openScanDialog() {
        val dialog = DeviceScanDialog(this, bluetoothAdapter()) { device ->
            selectedDevice = device
            log("Selected ${device.name ?: device.address} (${device.address})")
            controller.connect(device)
        }
        dialog.show()
    }

    @Suppress("MissingPermission")
    private fun bluetoothAdapter() = android.bluetooth.BluetoothAdapter.getDefaultAdapter()

    private fun missingPermissions(): List<String> {
        val required = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            listOf(
                Manifest.permission.BLUETOOTH_SCAN,
                Manifest.permission.BLUETOOTH_CONNECT
            )
        } else {
            listOf(Manifest.permission.ACCESS_FINE_LOCATION)
        }
        return required.filter {
            ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
        }
    }

    private fun updateState(state: BluetoothController.State) {
        runOnUiThread {
            val color = when (state) {
                BluetoothController.State.CONNECTED -> "#4CAF50"
                BluetoothController.State.CONNECTING -> "#E5C07B"
                BluetoothController.State.DISCONNECTED -> "#E06C75"
                BluetoothController.State.IDLE -> "#9AA3B0"
            }
            ledDot.setTextColor(Color.parseColor(color))
            pnpButton.isEnabled = state == BluetoothController.State.CONNECTED
        }
    }

    private fun clearLog() {
        runOnUiThread {
            logBuffer.setLength(0)
            logView.text = ""
        }
    }

    private fun log(line: String) {
        runOnUiThread {
            logBuffer.append(line).append('\n')
            // Keep the buffer bounded so a long session stays responsive.
            if (logBuffer.length > 60_000) {
                val overflow = logBuffer.length - 60_000
                logBuffer.delete(0, overflow)
            }
            logView.text = logBuffer.toString()
            logScroll.post { logScroll.fullScroll(View.FOCUS_DOWN) }
        }
    }

    private fun toast(msg: String) {
        runOnUiThread { Toast.makeText(this, msg, Toast.LENGTH_SHORT).show() }
    }
}
