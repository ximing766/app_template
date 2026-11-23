package com.uwb.responder

import android.annotation.SuppressLint
import android.app.Dialog
import android.bluetooth.BluetoothAdapter
import android.bluetooth.BluetoothDevice
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.os.Build
import android.os.Bundle
import android.view.LayoutInflater
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.BaseAdapter
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.TextView

/**
 * Device picker for classic-Bluetooth discovery.
 *
 * Paired devices are listed immediately; devices found during the scan are
 * appended as they arrive. Classic discovery stops after ~12 s, so the scan is
 * restarted automatically while the dialog is open - a board that is only
 * powered on later still shows up.
 */
class DeviceScanDialog(
    context: Context,
    private val adapter: BluetoothAdapter?,
    private val onDeviceSelected: (BluetoothDevice) -> Unit
) : Dialog(context) {

    private data class Entry(
        val device: BluetoothDevice,
        val address: String,
        val name: String,
        val rssi: Int?,
        val paired: Boolean
    ) {
        val detail: String
            get() = buildString {
                append(address)
                rssi?.let { append("  ·  ").append(it).append(" dBm") }
                if (paired) append("  ·  paired")
            }
    }

    private class DeviceAdapter(private val context: Context) : BaseAdapter() {
        private val items = mutableListOf<Entry>()

        fun submit(entries: List<Entry>) {
            items.clear()
            items.addAll(entries)
            notifyDataSetChanged()
        }

        override fun getCount(): Int = items.size
        override fun getItem(position: Int): Entry = items[position]
        override fun getItemId(position: Int): Long = position.toLong()

        override fun getView(position: Int, convertView: View?, parent: ViewGroup): View {
            val view = convertView
                ?: LayoutInflater.from(context).inflate(R.layout.item_device, parent, false)
            val entry = items[position]
            view.findViewById<TextView>(R.id.device_name).text = entry.name
            view.findViewById<TextView>(R.id.device_detail).text = entry.detail
            return view
        }
    }

    private val devices = LinkedHashMap<String, Entry>()  // address -> entry
    private val listAdapter = DeviceAdapter(context)
    private lateinit var statusView: TextView
    private lateinit var listView: ListView
    private var receiver: BroadcastReceiver? = null
    private var startError: String? = null

    init {
        setContentView(buildContent())
        val width = (context.resources.displayMetrics.widthPixels * 0.92).toInt()
        window?.setLayout(width, ViewGroup.LayoutParams.WRAP_CONTENT)
    }

    private fun buildContent(): LinearLayout {
        val root = LinearLayout(context).apply {
            orientation = LinearLayout.VERTICAL
            setPadding(dp(20), dp(18), dp(20), dp(12))
        }

        root.addView(
            TextView(context).apply {
                text = context.getString(R.string.scan_title)
                textSize = 18f
                setTextColor(context.getColor(R.color.text_primary))
            }
        )

        statusView = TextView(context).apply {
            textSize = 13f
            setTextColor(context.getColor(R.color.text_secondary))
            setPadding(0, dp(4), 0, dp(10))
        }
        root.addView(statusView)

        listView = ListView(context).apply {
            adapter = listAdapter
            divider = null
            dividerHeight = 0
        }
        root.addView(
            listView,
            LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(340))
        )
        listView.setOnItemClickListener { _, _, position, _ ->
            val entry = listAdapter.getItem(position)
            stopDiscovery()
            dismiss()
            onDeviceSelected(entry.device)
        }

        val buttons = LinearLayout(context).apply {
            orientation = LinearLayout.HORIZONTAL
            gravity = android.view.Gravity.END
            setPadding(0, dp(10), 0, 0)
        }
        buttons.addView(
            Button(context).apply {
                text = context.getString(R.string.scan_again)
                setOnClickListener { restartScan() }
            }
        )
        buttons.addView(
            Button(context).apply {
                text = context.getString(R.string.cancel)
                setOnClickListener { dismiss() }
            }
        )
        root.addView(buttons)

        loadBonded()
        return root
    }

    @SuppressLint("MissingPermission")
    private fun loadBonded() {
        try {
            adapter?.bondedDevices?.forEach { addDevice(it, null, paired = true) }
            refresh()
        } catch (_: SecurityException) {
            // BLUETOOTH_CONNECT is missing; the scan will report that separately.
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        // Dialog.show() flips isShowing after onCreate(), so start the first
        // round once the window is actually on screen.
        listView.post { startDiscovery() }
    }

    @SuppressLint("MissingPermission")
    private fun addDevice(device: BluetoothDevice, rssi: Int?, paired: Boolean) {
        val address = device.address ?: return
        val scannedName = try {
            device.name
        } catch (_: SecurityException) {
            null
        }
        val existing = devices[address]
        // Keep a real name already known for this address; otherwise take the
        // best name available (bonded list always has one).
        val knownName = existing?.name?.takeIf { it != address }
        val name = knownName ?: scannedName ?: address
        devices[address] = Entry(
            device = device,
            address = address,
            name = name,
            rssi = rssi ?: existing?.rssi,
            paired = paired || existing?.paired == true
        )
        refresh()
    }

    private fun refresh() {
        val sorted = devices.values.sortedWith(
            compareByDescending<Entry> { it.paired }.thenBy { it.name.lowercase() }
        )
        listAdapter.submit(sorted)
        updateStatus()
    }

    private fun updateStatus() {
        val error = startError
        if (error != null) {
            statusView.text = error
            return
        }
        statusView.text = if (receiver == null) {
            context.getString(R.string.scan_idle)
        } else {
            context.getString(R.string.scan_progress, devices.values.count { !it.paired })
        }
    }

    @SuppressLint("MissingPermission")
    private fun startDiscovery() {
        if (!isShowing) return
        if (adapter == null) {
            startError = context.getString(R.string.scan_no_adapter)
            updateStatus()
            return
        }
        if (receiver != null) return

        val filter = IntentFilter().apply {
            addAction(BluetoothDevice.ACTION_FOUND)
            addAction(BluetoothAdapter.ACTION_DISCOVERY_STARTED)
            addAction(BluetoothAdapter.ACTION_DISCOVERY_FINISHED)
        }
        val recv = object : BroadcastReceiver() {
            override fun onReceive(ctx: Context?, intent: Intent?) {
                val event = intent ?: return
                when (event.action) {
                    BluetoothDevice.ACTION_FOUND -> {
                        @Suppress("DEPRECATION")
                        val device =
                            event.getParcelableExtra(BluetoothDevice.EXTRA_DEVICE) as? BluetoothDevice
                        val rssi = event.getShortExtra(BluetoothDevice.EXTRA_RSSI, Short.MIN_VALUE)
                        device?.let {
                            addDevice(it, if (rssi == Short.MIN_VALUE) null else rssi.toInt(), false)
                        }
                    }
                    BluetoothAdapter.ACTION_DISCOVERY_FINISHED ->
                        if (isShowing) listView.postDelayed({ beginDiscovery() }, 400)
                }
            }
        }
        receiver = recv
        // ACTION_FOUND is a system broadcast: RECEIVER_EXPORTED (or no flag on
        // API < 33) is required, RECEIVER_NOT_EXPORTED drops it silently.
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            context.registerReceiver(recv, filter, Context.RECEIVER_EXPORTED)
        } else {
            context.registerReceiver(recv, filter)
        }

        startError = null
        updateStatus()
        beginDiscovery()
    }

    /** One discovery round; called again whenever a round times out. */
    @SuppressLint("MissingPermission")
    private fun beginDiscovery() {
        val bt = adapter ?: return
        if (!isShowing) return
        startError = null
        val started = try {
            if (bt.isDiscovering) bt.cancelDiscovery()
            bt.startDiscovery()
        } catch (_: SecurityException) {
            startError = context.getString(R.string.scan_no_permission)
            false
        }
        if (!started && startError == null) {
            startError = context.getString(R.string.scan_busy)
            listView.postDelayed({ restartScan() }, 1500)
        }
        updateStatus()
    }

    @SuppressLint("MissingPermission")
    private fun restartScan() {
        if (!isShowing) return
        stopDiscovery()
        startDiscovery()
    }

    @SuppressLint("MissingPermission")
    private fun stopDiscovery() {
        receiver?.let { runCatching { context.unregisterReceiver(it) } }
        receiver = null
        runCatching { adapter?.cancelDiscovery() }
    }

    override fun dismiss() {
        stopDiscovery()
        super.dismiss()
    }

    private fun dp(value: Int): Int =
        (value * context.resources.displayMetrics.density).toInt()
}
