package org.easycontrol

import android.Manifest
import android.app.Activity
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.SharedPreferences
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import android.os.SystemClock
import android.text.Editable
import android.view.Gravity
import android.text.TextWatcher
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.inputmethod.InputMethodManager
import android.widget.Button
import android.widget.EditText
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.SeekBar
import android.widget.TextView
import android.widget.ToggleButton
import org.json.JSONObject
import kotlin.math.max

private const val REQUEST_SCAN = 42
private const val REQUEST_NOTIFICATIONS = 7

class MainActivity : Activity() {
    private lateinit var client: RemoteClient
    private val statusReceiver = object : BroadcastReceiver() {
        override fun onReceive(context: Context, intent: Intent) {
            val message = intent.getStringExtra(ControlSession.STATUS_EXTRA) ?: return
            setStatus(message)
            if (message == "Conectado") {
                onConnected(ControlSession.desiredHost.ifEmpty { ControlSession.savedHost() })
            }
        }
    }
    private lateinit var prefs: SharedPreferences
    private lateinit var deviceList: ViewGroup
    private lateinit var hostField: EditText
    private lateinit var speedLive: SeekBar
    private lateinit var mainPad: Gestures
    private lateinit var stripPad: Gestures
    private lateinit var connectPanel: ViewGroup
    private lateinit var padPanel: ViewGroup
    private lateinit var settingsPanel: View
    private lateinit var pad: PadView
    private lateinit var strip: PadView
    private lateinit var actionsRow: View
    private lateinit var modsRow: ViewGroup
    private lateinit var keysRow: ViewGroup
    private lateinit var extraRow: ViewGroup
    private lateinit var field: EditText
    private lateinit var keyboardButton: ToggleButton
    private lateinit var onlyPadButton: ToggleButton
    private lateinit var onlyKeysButton: ToggleButton
    private lateinit var inputManager: InputMethodManager
    private val mods = mutableListOf<String>()
    private val modButtons = mutableListOf<ToggleButton>()
    private var previousText = ""
    private var showKeyboard = false
    private var onlyPad = false
    private var onlyKeys = false
    private var showSettings = false

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContentView(R.layout.activity_main)

        ControlSession.init(applicationContext)
        prefs = ControlSession.prefs
        // El cliente vive en el servicio: al volver a la app seguimos conectados.
        client = ControlSession.client
        startBackground()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED
        ) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), REQUEST_NOTIFICATIONS)
        }

        pad = findViewById(R.id.pad)
        strip = findViewById(R.id.strip)
        mainPad = Gestures(send = { message -> client.send(message) }, onTouch = { point -> pad.onPoint(point) })
        stripPad = Gestures(send = { message -> client.send(message) }, onTouch = { point -> strip.onPoint(point) })
        pad.engine = mainPad
        strip.engine = stripPad

        connectPanel = findViewById(R.id.connectPanel)
        padPanel = findViewById(R.id.padPanel)
        settingsPanel = findViewById(R.id.settingsPanel)
        actionsRow = findViewById(R.id.actionsRow)
        modsRow = findViewById(R.id.modsRow)
        keysRow = findViewById(R.id.keysRow)
        extraRow = findViewById(R.id.extraRow)
        field = findViewById(R.id.field)
        deviceList = findViewById(R.id.deviceList)
        hostField = findViewById(R.id.host)
        speedLive = findViewById(R.id.speedLive)
        hostField.setText(prefs.getString("host", "") ?: "")
        keyboardButton = findViewById(R.id.keyboard)
        onlyPadButton = findViewById(R.id.onlyPad)
        onlyKeysButton = findViewById(R.id.onlyKeys)
        inputManager = getSystemService(Context.INPUT_METHOD_SERVICE) as InputMethodManager

        // El IME no redimensiona la ventana (adjustNothing): el root reserva
        // su altura para que el campo y los botones queden sobre el teclado.
        val root = findViewById<View>(R.id.root)
        val baseBottomPadding = root.paddingBottom
        root.setOnApplyWindowInsetsListener { view, insets ->
            val imeBottom = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                insets.getInsets(WindowInsets.Type.ime()).bottom
            } else {
                @Suppress("DEPRECATION")
                insets.systemWindowInsetBottom
            }
            view.setPadding(
                view.paddingLeft,
                view.paddingTop,
                view.paddingRight,
                baseBottomPadding + imeBottom,
            )
            insets
        }

        speedLive.progress = prefs.getInt("sensitivity", 100)
        speedLive.setOnSeekBarChangeListener(object : SeekBar.OnSeekBarChangeListener {
            override fun onProgressChanged(seekBar: SeekBar?, progress: Int, fromUser: Boolean) {
                if (!fromUser) return
                val value = sensitivity(progress)
                mainPad.sensitivity = value
                stripPad.sensitivity = value
                prefs.edit().putInt("sensitivity", progress).apply()
            }
            override fun onStartTrackingTouch(seekBar: SeekBar?) = Unit
            override fun onStopTrackingTouch(seekBar: SeekBar?) = Unit
        })
        renderDevices()

        findViewById<Button>(R.id.connect).setOnClickListener {
            val host = findViewById<EditText>(R.id.host).text.toString()
            val pin = findViewById<EditText>(R.id.pin).text.toString()
            setStatus("Conectando con el PC…")
            ControlService.connect(this, host, pin = pin)
        }

        findViewById<Button>(R.id.scan).setOnClickListener {
            startActivityForResult(Intent(this, ScanActivity::class.java), REQUEST_SCAN)
        }

        // «Ajustes» e «Inicio» viven en el menú desplegable.
        findViewById<Button>(R.id.menu).setOnClickListener { anchor ->
            PopupMenu(this, anchor).apply {
                menu.add("Ajustes").setOnMenuItemClickListener {
                    showSettings = true
                    applyLayout()
                    true
                }
                menu.add("Inicio").setOnMenuItemClickListener {
                    goHome()
                    true
                }
                show()
            }
        }

        findViewById<Button>(R.id.closeSettings).setOnClickListener {
            showSettings = false
            applyLayout()
        }

        findViewById<Button>(R.id.wake).setOnClickListener {
            Thread {
                val sent = client.wake()
                setStatus(
                    if (sent) "Magic packet enviado al PC"
                    else "El PC no dio su MAC; conéctate una vez para habilitar Wake",
                )
            }.start()
        }

        keyboardButton.setOnCheckedChangeListener { _, checked ->
            showKeyboard = checked
            applyLayout()
            if (checked) {
                field.requestFocus()
                inputManager.showSoftInput(field, InputMethodManager.SHOW_IMPLICIT)
            } else {
                inputManager.hideSoftInputFromWindow(field.windowToken, 0)
                field.clearFocus()
            }
        }
        onlyPadButton.setOnCheckedChangeListener { _, checked ->
            if (checked && onlyKeys) {
                onlyKeys = false
                onlyKeysButton.isChecked = false
            }
            onlyPad = checked
            applyLayout()
        }
        onlyKeysButton.setOnCheckedChangeListener { _, checked ->
            if (checked && onlyPad) {
                onlyPad = false
                onlyPadButton.isChecked = false
            }
            onlyKeys = checked
            applyLayout()
        }

        field.addTextChangedListener(object : TextWatcher {
            override fun beforeTextChanged(s: CharSequence?, start: Int, count: Int, after: Int) = Unit
            override fun onTextChanged(s: CharSequence?, start: Int, before: Int, count: Int) = Unit
            override fun afterTextChanged(editable: Editable) = onText(editable.toString())
        })

        wireTags(padPanel)
        applyLayout()

        // Sólo debug: simula el escaneo con `adb shell am start --es qr ...`.
        if (BuildConfig.DEBUG) {
            intent.getStringExtra("qr")?.let { payload ->
                onActivityResult(REQUEST_SCAN, RESULT_OK, Intent().putExtra("qr", payload))
            }
        }
    }

    private fun setStatus(message: String) {
        runOnUiThread { findViewById<TextView>(R.id.status).text = message }
    }

    private fun startBackground() {
        try {
            ControlService.start(this)
        } catch (exc: Exception) {
            setStatus("No se pudo iniciar el servicio en segundo plano: ${exc.message}")
        }
    }

    override fun onStart() {
        super.onStart()
        val filter = IntentFilter(ControlSession.STATUS_ACTION)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            registerReceiver(statusReceiver, filter, Context.RECEIVER_NOT_EXPORTED)
        } else {
            registerReceiver(statusReceiver, filter)
        }
        if (client.connected) {
            onConnected(ControlSession.desiredHost.ifEmpty { ControlSession.savedHost() })
        }
    }

    override fun onStop() {
        unregisterReceiver(statusReceiver)
        super.onStop()
    }

    /** El QR del servidor trae IP, secreto de un solo uso y huella del certificado. */
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (requestCode != REQUEST_SCAN || resultCode != RESULT_OK) return
        val qr = try {
            JSONObject(data?.getStringExtra("qr") ?: return)
        } catch (_: Exception) {
            setStatus("QR no válido")
            return
        }
        val host = try {
            qr.getString("h").trim()
        } catch (_: Exception) {
            setStatus("QR no válido")
            return
        }
        val secret = qr.optString("s", "")
        val fingerprint = qr.optString("f", "")
        hostField.setText(host)
        val hosts = HashSet(prefs.getStringSet("hosts", emptySet()).orEmpty())
        hosts.add(host)
        prefs.edit().putStringSet("hosts", hosts).putString("host", host).apply()
        renderDevices()
        setStatus("Conectando por QR…")
        ControlService.connect(this, host, secret = secret, fingerprint = fingerprint)
    }

    /** Estado común tras emparejar por PIN, token o QR. */
    private fun onConnected(host: String) {
        listOf(R.id.host, R.id.pin).forEach { id ->
            val entry = findViewById<EditText>(id)
            inputManager.hideSoftInputFromWindow(entry.windowToken, 0)
            entry.clearFocus()
        }
        val hosts = HashSet(prefs.getStringSet("hosts", emptySet()).orEmpty())
        hosts.add(host)
        prefs.edit().putStringSet("hosts", hosts).putString("host", host).apply()
        renderDevices()
        connectPanel.visibility = View.GONE
        padPanel.visibility = View.VISIBLE
        val ignoreUntil = SystemClock.uptimeMillis() + 300
        pad.ignoreUntil = ignoreUntil
        strip.ignoreUntil = ignoreUntil
    }

    private fun goHome() {
        ControlService.disconnect(this)
        inputManager.hideSoftInputFromWindow(field.windowToken, 0)
        field.clearFocus()
        showSettings = false
        showKeyboard = false
        onlyPad = false
        onlyKeys = false
        keyboardButton.isChecked = false
        onlyPadButton.isChecked = false
        onlyKeysButton.isChecked = false
        field.setText("")
        previousText = ""
        clearMods()
        padPanel.visibility = View.GONE
        connectPanel.visibility = View.VISIBLE
        renderDevices()
        applyLayout()
        setStatus(getString(R.string.status_initial))
    }

    /** La primera pantalla muestra los PCs ya emparejados, con su MAC para WoL. */
    private fun renderDevices() {
        deviceList.removeAllViews()
        val hosts = prefs.getStringSet("hosts", emptySet()).orEmpty().sorted()
        if (hosts.isEmpty()) {
            TextView(this).apply {
                text = getString(R.string.no_devices)
                textSize = 12f
                setPadding(0, 4, 0, 8)
            }.also(deviceList::addView)
            return
        }
        for (host in hosts) {
            val row = LinearLayout(this).apply {
                orientation = LinearLayout.HORIZONTAL
                gravity = Gravity.CENTER_VERTICAL
            }
            Button(this).apply {
                text = if (client.mac.isEmpty()) host else "$host · ${client.mac}"
                isAllCaps = false
                layoutParams = LinearLayout.LayoutParams(0, LinearLayout.LayoutParams.WRAP_CONTENT, 1f)
                setOnClickListener {
                    hostField.setText(host)
                    this@MainActivity.findViewById<EditText>(R.id.pin).requestFocus()
                    setStatus("IP de $host cargada · escribe el PIN")
                }
            }.also(row::addView)
            Button(this).apply {
                text = "✕"
                layoutParams = LinearLayout.LayoutParams(
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                    LinearLayout.LayoutParams.WRAP_CONTENT,
                )
                setOnClickListener {
                    val rest = HashSet(prefs.getStringSet("hosts", emptySet()).orEmpty())
                    rest.remove(host)
                    client.forget(host)
                    prefs.edit().putStringSet("hosts", rest).remove("host").apply()
                    hostField.setText("")
                    renderDevices()
                    setStatus("Dispositivo borrado")
                }
            }.also(row::addView)
            deviceList.addView(row)
        }
    }

    private fun sensitivity(progress: Int): Double = max(0.5, progress / 100.0)

    private fun wireTags(view: View) {
        if (view is ViewGroup) {
            for (index in 0 until view.childCount) wireTags(view.getChildAt(index))
        }
        val tag = view.tag as? String ?: return
        when {
            tag.startsWith("button:") -> view.setOnClickListener {
                client.send(Protocol.button(tag.removePrefix("button:"), "click"))
            }
            tag.startsWith("key:") -> view.setOnClickListener { pressKey(tag.removePrefix("key:")) }
            tag.startsWith("mod:") -> {
                val name = tag.removePrefix("mod:")
                val button = view as ToggleButton
                modButtons.add(button)
                button.setOnCheckedChangeListener { _, checked -> toggleMod(name, checked) }
            }
        }
    }

    private fun toggleMod(name: String, active: Boolean) {
        if (active && name !in mods) mods.add(name)
        if (!active && name in mods) mods.remove(name)
    }

    private fun clearMods() {
        mods.clear()
        modButtons.forEach { it.isChecked = false }
    }

    private fun pressKey(name: String) {
        client.send(Protocol.key(name, mods.toList()))
        clearMods()
    }

    private fun onText(value: String) {
        var common = 0
        while (common < minOf(previousText.length, value.length) && previousText[common] == value[common]) {
            common++
        }
        val backspaces = previousText.length - common
        val added = value.substring(common)
        if (mods.isNotEmpty() && backspaces == 0 && added.length == 1 && added[0].isLetterOrDigit()) {
            client.send(Protocol.key(added.lowercase(), mods.toList()))
            clearMods()
        } else {
            repeat(backspaces) { index ->
                client.send(Protocol.key("backspace", if (index == 0) mods.toList() else emptyList()))
            }
            if (added.isNotEmpty()) client.send(Protocol.text(added))
            if (backspaces > 0 || added.isNotEmpty()) clearMods()
        }
        previousText = value
    }

    private fun applyLayout() {
        val bigKeys = onlyKeys && !showSettings

        pad.visibility = if (onlyKeys && !showSettings) View.GONE else View.VISIBLE
        strip.visibility = if (onlyPad || onlyKeys || !showKeyboard || showSettings) View.GONE else View.VISIBLE
        actionsRow.visibility = if (onlyPad || onlyKeys || showSettings) View.GONE else View.VISIBLE

        modsRow.visibility = if (onlyPad || showSettings) View.GONE else View.VISIBLE
        keysRow.visibility = if (onlyPad || showSettings) View.GONE else View.VISIBLE
        extraRow.visibility =
            if (onlyPad || showSettings || (!showKeyboard && !onlyKeys)) View.GONE else View.VISIBLE
        field.visibility = if (onlyPad || !showKeyboard || showSettings) View.GONE else View.VISIBLE
        settingsPanel.visibility = if (showSettings) View.VISIBLE else View.GONE

        // «Solo teclas»: las filas de teclas se reparten todo el alto y sus
        // botones crecen con ellas. La fila de Menú/Solo pad/Solo teclas no cambia.
        val padParams = pad.layoutParams as LinearLayout.LayoutParams
        padParams.weight = if (bigKeys) 0f else 1f
        pad.layoutParams = padParams

        listOf(modsRow, keysRow, extraRow).forEach { row ->
            val params = row.layoutParams as LinearLayout.LayoutParams
            params.height = if (bigKeys) 0 else LinearLayout.LayoutParams.WRAP_CONTENT
            params.weight = if (bigKeys) 1f else 0f
            row.layoutParams = params
            for (index in 0 until row.childCount) {
                val child = row.getChildAt(index)
                val childParams = child.layoutParams as LinearLayout.LayoutParams
                childParams.height =
                    if (bigKeys) LinearLayout.LayoutParams.MATCH_PARENT
                    else LinearLayout.LayoutParams.WRAP_CONTENT
                child.layoutParams = childParams
            }
        }
    }

    override fun onDestroy() {
        // No desconectamos aquí: el servicio mantiene el control en segundo plano.
        super.onDestroy()
    }
}
