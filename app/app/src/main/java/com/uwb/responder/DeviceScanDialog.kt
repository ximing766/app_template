package com.uwb.responder

import android.app.Dialog
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Bundle
import android.view.ViewGroup
import android.widget.ArrayAdapter
import android.widget.Button
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.TextView
import androidx.core.content.ContextCompat

/**
 * Popup dialog for classic-Bluetooth discovery, so scanning never occupies the
 * main layout. Lists already-paired devices first, then devices found during
 * discovery. Selecting one closes the dialog and returns it via the callback.
 */
class DeviceScanDialog(
    context: Context,
    private val adapter: BluetoothAdapter?,
    private val onDeviceSelected: (BluetoothDevice) -> Unit
) : Dialog(context) {

    private val found = LinkedHashMap<String, BluetoothDevice>()  // display -> device
    private var listAdapter: ArrayAdapter<String>? = null
    private var receiver: BroadcastReceiver? = null

    init {
        setContentView(buildContent())
        // Make the popup wide enough to read full device names.
        val width = (context.resources.displayMetrics.widthPixels * 0.92).toInt()
        window?.setLayout(width, ViewGroup.LayoutParams.WRAP_CONTENT)
    }

    private fun buildContent(): LinearLayout {
        val root = LinearLayout(context)
        root.orientation = LinearLayout.VERTICAL
        root.setPadding(24, 24, 24, 16)

        val title = TextView(context)
        title.text = "Scan Bluetooth devices"
        title.textSize = 18f
        title.setPadding(0, 0, 0, 12)
        root.addView(title)

        val list = ListView(context)
        listAdapter = ArrayAdapter(context, android.R.layout.simple_list_item_1)
        list.adapter = listAdapter
        val lp = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.MATCH_PARENT, dp(360)
        )
        root.addView(list, lp)

        val cancel = Button(context)
        cancel.text = "Cancel"
        cancel.setOnClickListener { dismiss() }
        val btnLp = LinearLayout.LayoutParams(
            ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT
        )
        btnLp.topMargin = 12
        root.addView(cancel, btnLp)

        list.setOnItemClickListener { _, _, position, _ ->
            val key = listAdapter?.getItem(position) ?: return@setOnItemClickListener
            found[key]?.let { device ->
                stopDiscovery()
                dismiss()
                onDeviceSelected(device)
            }
        }

        // Pre-populate with bonded devices.
        try {
            @Suppress("MissingPermission")
            val bonded = adapter?.bondedDevices ?: emptySet()
            for (device in bonded) {
                addDevice(device, "(paired)")
            }
        } catch (_: SecurityException) {
            // Permission was revoked between the check and this call.
        }

        return root
    }

    private fun dp(value: Int): Int =
        (value * context.resources.displayMetrics.density).toInt()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        startDiscovery()
    }

    private fun addDevice(device: BluetoothDevice, tag: String = "") {
        val name = device.name ?: "Unknown"
        val key = "$name ${device.address} $tag".trim()
        if (found.containsKey(key)) return
        found[key] = device
        listAdapter?.add(key)
    }

    private fun startDiscovery() {
        val adapter = adapter ?: return
        val filter = IntentFilter().apply {
            addAction(BluetoothDevice.ACTION_FOUND)
            addAction(BluetoothAdapter.ACTION_DISCOVERY_STARTED)
            addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED)
        }
        val recv = object : BroadcastReceiver() {
            override fun onReceive(ctx: Context?, intent: Intent?) {
                when (intent?.action) {
                    BluetoothDevice.ACTION_FOUND -> {
                        val device = intent.getParcelableExtra<BluetoothDevice>(
                            BluetoothDevice.EXTRA_DEVICE
                        )
                        device?.let { addDevice(it) }
                    }
                    BluetoothAdapter.ACTION_DISCOVERY_FINISHED -> {
                        listAdapter?.add("(scan finished)")
                    }
                }
            }
        }
        receiver = recv
        ContextCompat.registerReceiver(
            context, recv, filter, ContextCompat.RECEIVER_NOT_EXPORTED
        )
        try {
            @Suppress("MissingPermission")
            adapter.startDiscovery()
        } catch (_: SecurityException) {
            listAdapter?.add("(!) permission denied for discovery")
        }
    }

    private fun stopDiscovery() {
        receiver?.let { runCatching { context.unregisterReceiver(it) } }
        receiver = null
        try {
            @Suppress("MissingPermission")
            adapter?.cancelDiscovery()
        } catch (_: SecurityException) {
        }
    }

    override fun dismiss() {
        stopDiscovery()
        super.dismiss()
    }
}
