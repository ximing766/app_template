package com.uwb.responder

import android.Manifest
import android.annotation.SuppressLint
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.bluetooth.BluetoothManager
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.location.LocationManager
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.View
import android.widget.Button
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat
import com.google.android.material.dialog.MaterialAlertDialogBuilder

/**
 * Responder-only Bluetooth PnP app.
 *
 * One compact screen: a status header, the device row (scan / select / connect)
 * and the PnP interaction log.
 */
class MainActivity : AppCompatActivity() {

    private lateinit var scanButton: Button
    private lateinit var pnpButton: Button
    private lateinit var clearButton: Button
    private lateinit var statusDot: TextView
    private lateinit var statusLabel: TextView
    private lateinit var deviceLabel: TextView
    private lateinit var logView: TextView
    private lateinit var logScroll: ScrollView

    private lateinit var controller: BluetoothController
    private var selectedDevice: BluetoothDevice? = null

    private val logBuffer = StringBuilder()

    private val permissionLauncher =
        registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
            if (missingPermissions().isEmpty()) {
                onScanClicked()
            } else {
                val hint = if (!hasFineLocation()) {
                    getString(R.string.need_precise_location)
                } else {
                    getString(R.string.need_bluetooth_permission)
                }
                log("(!) $hint")
                toast(hint)
            }
        }

    private val enableBluetoothLauncher =
        registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { result ->
            if (result.resultCode == RESULT_OK) onScanClicked() else toast(getString(R.string.bluetooth_off))
        }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        scanButton = findViewById(R.id.scan_button)
        pnpButton = findViewById(R.id.pnp_button)
        clearButton = findViewById(R.id.clear_button)
        statusDot = findViewById(R.id.status_dot)
        statusLabel = findViewById(R.id.status_label)
        deviceLabel = findViewById(R.id.device_name)
        logView = findViewById(R.id.log_view)
        logScroll = findViewById(R.id.log_scroll)

        controller = BluetoothController(
            onLog = { log(it) },
            onStateChange = { state -> updateState(state) }
        )

        scanButton.setOnClickListener { onScanClicked() }
        pnpButton.setOnClickListener { onPnpClicked() }
        clearButton.setOnClickListener { clearLog() }

        deviceLabel.text = getString(R.string.device_none)
        updateState(BluetoothController.State.IDLE)
        log(getString(R.string.log_ready))
    }

    override fun onDestroy() {
        super.onDestroy()
        controller.disconnect()
    }

    private fun onScanClicked() {
        if (!controller.isSupported) {
            toast(getString(R.string.bluetooth_unsupported))
            return
        }
        val missing = missingPermissions()
        if (missing.isNotEmpty()) {
            permissionLauncher.launch(missing.toTypedArray())
            return
        }
        val adapter = bluetoothAdapter()
        if (adapter == null || !adapter.isEnabled) {
            enableBluetoothLauncher.launch(Intent(BluetoothAdapter.ACTION_REQUEST_ENABLE))
            return
        }
        checkLocationThenScan()
    }

    private fun checkLocationThenScan() {
        // Without neverForLocation Android treats scan results as location data:
        // the location toggle must be on or discovery returns nothing at all.
        if (!isLocationEnabled()) {
            MaterialAlertDialogBuilder(this)
                .setTitle(R.string.location_off_title)
                .setMessage(R.string.location_off_message)
                .setPositiveButton(R.string.open_settings) { _, _ ->
                    startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS))
                }
                .setNegativeButton(R.string.cancel, null)
                .show()
            return
        }
        openScanDialog()
    }

    private fun onPnpClicked() {
        if (selectedDevice == null) {
            toast(getString(R.string.select_device_first))
            return
        }
        if (!controller.isConnected()) {
            toast(getString(R.string.not_connected))
            return
        }
        pnpButton.isEnabled = false
        log("Starting responder PnP ...")
        Thread {
            ResponderConfig(controller, onLog = { log(it) }, onFinished = {
                runOnUiThread { pnpButton.isEnabled = controller.isConnected() }
            }).run()
        }.start()
    }

    @SuppressLint("MissingPermission")
    private fun openScanDialog() {
        DeviceScanDialog(this, bluetoothAdapter()) { device ->
            selectedDevice = device
            deviceLabel.text = device.name ?: device.address
            log("Selected ${device.name ?: "?"} (${device.address})")
            controller.connect(device)
        }.show()
    }

    @SuppressLint("MissingPermission")
    private fun bluetoothAdapter(): BluetoothAdapter? =
        (getSystemService(Context.BLUETOOTH_SERVICE) as? BluetoothManager)?.adapter
            ?: BluetoothAdapter.getDefaultAdapter()

    private fun requiredPermissions(): List<String> = buildList {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            add(Manifest.permission.BLUETOOTH_SCAN)
            add(Manifest.permission.BLUETOOTH_CONNECT)
        }
        // Android 12+ rejects a FINE-only request, so both are requested together.
        add(Manifest.permission.ACCESS_FINE_LOCATION)
        add(Manifest.permission.ACCESS_COARSE_LOCATION)
    }

    private fun missingPermissions(): List<String> = requiredPermissions().filter {
        ContextCompat.checkSelfPermission(this, it) != PackageManager.PERMISSION_GRANTED
    }

    private fun hasFineLocation(): Boolean =
        ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) ==
            PackageManager.PERMISSION_GRANTED

    private fun isLocationEnabled(): Boolean {
        val manager = getSystemService(Context.LOCATION_SERVICE) as? LocationManager ?: return true
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
            manager.isLocationEnabled
        } else {
            manager.isProviderEnabled(LocationManager.GPS_PROVIDER) ||
                manager.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
        }
    }

    private fun updateState(state: BluetoothController.State) {
        runOnUiThread {
            val (colorRes, textRes) = when (state) {
                BluetoothController.State.CONNECTED -> R.color.state_connected to R.string.state_connected
                BluetoothController.State.CONNECTING -> R.color.state_connecting to R.string.state_connecting
                BluetoothController.State.DISCONNECTED -> R.color.state_off to R.string.state_disconnected
                BluetoothController.State.IDLE -> R.color.state_off to R.string.state_idle
            }
            statusDot.setTextColor(ContextCompat.getColor(this, colorRes))
            statusLabel.setText(textRes)
            statusLabel.setTextColor(ContextCompat.getColor(this, colorRes))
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
                logBuffer.delete(0, logBuffer.length - 60_000)
            }
            logView.text = logBuffer.toString()
            logScroll.post { logScroll.fullScroll(View.FOCUS_DOWN) }
        }
    }

    private fun toast(msg: String) {
        runOnUiThread { Toast.makeText(this, msg, Toast.LENGTH_SHORT).show() }
    }
}
