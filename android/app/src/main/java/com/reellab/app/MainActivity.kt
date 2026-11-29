package com.reellab.app

import android.Manifest
import android.annotation.SuppressLint
import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Bundle
import android.os.Environment
import android.os.Handler
import android.os.Looper
import android.provider.MediaStore
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Toast
import androidx.activity.ComponentActivity
import androidx.activity.OnBackPressedCallback
import androidx.activity.result.contract.ActivityResultContracts
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.io.FileOutputStream
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.HttpURLConnection
import java.net.InetAddress
import java.net.Inet4Address
import java.net.NetworkInterface
import java.net.SocketTimeoutException
import java.net.URL
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * A thin shell around the ReelLab companion web app that runs on the user's PC.
 * The phone only picks files, shows the UI and saves the finished reel; all editing happens on the PC.
 */
class MainActivity : ComponentActivity() {
    companion object {
        const val PORT = 8770
        const val DISCOVERY_PORT = 8771
        const val CONNECT_PAGE = "file:///android_asset/connect.html"
    }

    internal lateinit var web: WebView
    private val main = Handler(Looper.getMainLooper())
    private val io = Executors.newCachedThreadPool()
    private val prefs by lazy { getSharedPreferences("reellab", Context.MODE_PRIVATE) }
    private var fileCallback: ValueCallback<Array<Uri>>? = null
    private var pendingShare: String? = null
    private var pendingSave: Pair<String, String>? = null
    private var base: String? = null

    private val pickFiles = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { res ->
        val data = res.data
        val uris = mutableListOf<Uri>()
        if (res.resultCode == RESULT_OK && data != null) {
            val clip = data.clipData
            if (clip != null) for (i in 0 until clip.itemCount) uris.add(clip.getItemAt(i).uri)
            else data.data?.let { uris.add(it) }
        }
        fileCallback?.onReceiveValue(uris.toTypedArray())
        fileCallback = null
    }

    private val albums by lazy { Albums(this) }
    @Volatile private var albumCancel = false

    private val videoPermissions: Array<String> = when {
        Build.VERSION.SDK_INT >= 34 -> arrayOf(Manifest.permission.READ_MEDIA_VIDEO, Manifest.permission.READ_MEDIA_VISUAL_USER_SELECTED)
        Build.VERSION.SDK_INT >= 33 -> arrayOf(Manifest.permission.READ_MEDIA_VIDEO)
        else -> arrayOf(Manifest.permission.READ_EXTERNAL_STORAGE)
    }
    private fun hasFullVideoAccess() = checkSelfPermission(videoPermissions[0]) == PackageManager.PERMISSION_GRANTED
    private fun hasAnyVideoAccess() = videoPermissions.any { checkSelfPermission(it) == PackageManager.PERMISSION_GRANTED }

    private val askVideos = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) { sendAlbums() }

    /** Tells the page which albums there are: onAlbums({albums:[...], partial}) or onAlbums({error}). */
    private fun sendAlbums() {
        if (!hasAnyVideoAccess()) {
            js("onAlbums", JSONObject().put("error", "ReelLab needs permission to see your videos. Allow it in Settings > Apps > ReelLab > Permissions."))
            return
        }
        io.execute {
            val r = try {
                JSONObject().put("albums", albums.list()).put("partial", !hasFullVideoAccess())
            } catch (e: Exception) { JSONObject().put("error", e.message ?: "can't read albums") }
            main.post { js("onAlbums", r) }
        }
    }

    private fun js(fn: String, arg: JSONObject) =
        web.evaluateJavascript("window.$fn && window.$fn($arg)", null)

    private val askStorage = registerForActivityResult(ActivityResultContracts.RequestPermission()) { ok ->
        val p = pendingSave; pendingSave = null
        if (ok && p != null) save(p.first, p.second) else if (p != null) toast("Allow storage to save the reel")
    }

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        web = WebView(this)
        setContentView(web)
        web.setBackgroundColor(0xFF0B0B0C.toInt())
        with(web.settings) {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
        }
        CookieManager.getInstance().setAcceptCookie(true)
        web.addJavascriptInterface(Bridge(), "ReelLabApp")
        web.webChromeClient = object : WebChromeClient() {
            override fun onShowFileChooser(view: WebView, cb: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = cb
                val types = params.acceptTypes.flatMap { it.split(",") }.map { it.trim() }.filter { it.isNotEmpty() }
                val mimes = types.map { t ->
                    when {
                        t.contains("/") -> t
                        t in listOf(".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg") -> "audio/*"
                        else -> "video/*"
                    }
                }.distinct().ifEmpty { listOf("*/*") }
                val i = Intent(Intent.ACTION_GET_CONTENT).apply {
                    addCategory(Intent.CATEGORY_OPENABLE)
                    type = if (mimes.size == 1) mimes[0] else "*/*"
                    if (mimes.size > 1) putExtra(Intent.EXTRA_MIME_TYPES, mimes.toTypedArray())
                    putExtra(Intent.EXTRA_ALLOW_MULTIPLE, params.mode == FileChooserParams.MODE_OPEN_MULTIPLE)
                }
                return try { pickFiles.launch(i); true } catch (e: Exception) { fileCallback = null; false }
            }
        }
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, req: WebResourceRequest): Boolean {
                val u = req.url.toString()
                val b = base
                if (u.startsWith(CONNECT_PAGE) || (b != null && u.startsWith(b))) return false
                // anything else (help links etc.) opens in the phone's browser
                try { startActivity(Intent(Intent.ACTION_VIEW, req.url)) } catch (_: Exception) {}
                return true
            }
            override fun onReceivedError(view: WebView, req: WebResourceRequest, err: WebResourceError) {
                if (req.isForMainFrame && !req.url.toString().startsWith("file:")) {
                    showConnect("Lost the connection to your computer. Is ReelLab still running there?")
                }
            }
            override fun onPageFinished(view: WebView, url: String) {
                val s = pendingShare
                if (s != null && base != null && url.startsWith(base!!)) {
                    pendingShare = null
                    view.evaluateJavascript("window.reellabShare && window.reellabShare(${JSONObject.quote(s)})", null)
                }
            }
        }
        web.setDownloadListener { url, _, _, _, _ -> save(url, "ReelLab_${System.currentTimeMillis()}.mp4") }

        onBackPressedDispatcher.addCallback(this, object : OnBackPressedCallback(true) {
            override fun handleOnBackPressed() {
                if (web.canGoBack()) web.goBack() else finish()
            }
        })

        handleShare(intent)
        val saved = prefs.getString("server", null)
        if (saved != null) {
            web.loadData(LOADING, "text/html", "utf-8")
            io.execute {
                val ok = hello(saved) != null
                main.post { if (ok) open(saved) else showConnect(null) }
            }
        } else showConnect(null)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        handleShare(intent)
        val s = pendingShare
        if (s != null && base != null) {
            pendingShare = null
            web.evaluateJavascript("window.reellabShare && window.reellabShare(${JSONObject.quote(s)})", null)
        }
    }

    private fun handleShare(i: Intent?) {
        if (i?.action != Intent.ACTION_SEND) return
        val text = i.getStringExtra(Intent.EXTRA_TEXT) ?: return
        pendingShare = Regex("https?://\\S+").find(text)?.value
    }

    private fun showConnect(error: String?) {
        base = null
        web.loadUrl(CONNECT_PAGE)
        if (error != null) main.postDelayed({ web.evaluateJavascript("onError(${JSONObject.quote(error)})", null) }, 400)
    }

    private fun open(url: String) {
        base = url
        prefs.edit().putString("server", url).apply()
        web.clearHistory()
        web.loadUrl("$url/")
    }

    /** Normalises "192.168.1.5", "192.168.1.5:8770" or "http://..." to http://host:port */
    private fun normalise(raw: String): String? {
        var s = raw.trim().trimEnd('/')
        if (s.isEmpty()) return null
        if (!s.startsWith("http://") && !s.startsWith("https://")) s = "http://$s"
        val u = try { Uri.parse(s) } catch (e: Exception) { return null }
        val host = u.host ?: return null
        // https (e.g. a Tailscale "serve" address) uses its normal port; plain http defaults to ReelLab's 8770
        if (u.port <= 0 && u.scheme == "https") return "https://$host"
        val port = if (u.port > 0) u.port else PORT
        return "${u.scheme}://$host:$port"
    }

    /** GET /api/hello; returns the server name if it is a ReelLab companion. */
    private fun hello(url: String, timeout: Int = 2500): String? = try {
        val c = URL("$url/api/hello").openConnection() as HttpURLConnection
        c.connectTimeout = timeout; c.readTimeout = timeout
        val body = c.inputStream.bufferedReader().readText()
        c.disconnect()
        val j = JSONObject(body)
        if (j.optString("app") == "ReelLab") j.optString("name", "Computer") else null
    } catch (e: Exception) { null }

    private fun discover() {
        val found = LinkedHashMap<String, String>()
        // 1) UDP broadcast: the companion answers on DISCOVERY_PORT
        val wifi = applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager
        val lock = wifi.createMulticastLock("reellab").apply { setReferenceCounted(false); acquire() }
        try {
            DatagramSocket().use { sock ->
                sock.broadcast = true
                sock.soTimeout = 400
                val msg = "REELLAB?".toByteArray()
                val targets = (broadcastAddresses() + InetAddress.getByName("255.255.255.255")).distinct()
                val end = System.currentTimeMillis() + 2000
                var lastSend = 0L
                while (System.currentTimeMillis() < end) {
                    if (System.currentTimeMillis() - lastSend > 600) {
                        for (t in targets) try { sock.send(DatagramPacket(msg, msg.size, t, DISCOVERY_PORT)) } catch (_: Exception) {}
                        lastSend = System.currentTimeMillis()
                    }
                    val buf = ByteArray(512)
                    val p = DatagramPacket(buf, buf.size)
                    try {
                        sock.receive(p)
                        val j = JSONObject(String(p.data, 0, p.length))
                        if (j.optString("app") == "ReelLab") {
                            val url = "http://${p.address.hostAddress}:${j.optInt("port", PORT)}"
                            found[url] = j.optString("name", "Computer")
                        }
                    } catch (_: SocketTimeoutException) {
                    } catch (_: Exception) {}
                }
            }
        } catch (_: Exception) {
        } finally { lock.release() }

        // 2) Fallback: some routers drop broadcasts, so ask every address on this /24 directly
        if (found.isEmpty()) {
            val pool = Executors.newFixedThreadPool(48)
            for (prefix in localPrefixes()) for (n in 1..254) {
                val url = "http://$prefix.$n:$PORT"
                pool.execute { hello(url, 700)?.let { name -> synchronized(found) { found[url] = name } } }
            }
            pool.shutdown()
            pool.awaitTermination(12, TimeUnit.SECONDS)
        }
        val arr = JSONArray()
        synchronized(found) { for ((u, n) in found) arr.put(JSONObject().put("url", u).put("name", n)) }
        main.post { web.evaluateJavascript("onFound($arr)", null) }
    }

    private fun ipv4s(): List<Pair<Inet4Address, Short>> = try {
        NetworkInterface.getNetworkInterfaces().toList()
            .filter { it.isUp && !it.isLoopback }
            .flatMap { it.interfaceAddresses }
            .mapNotNull { a -> (a.address as? Inet4Address)?.let { it to a.networkPrefixLength } }
            .filter { it.first.isSiteLocalAddress }
    } catch (e: Exception) { emptyList() }

    private fun broadcastAddresses(): List<InetAddress> = try {
        NetworkInterface.getNetworkInterfaces().toList()
            .filter { it.isUp && !it.isLoopback }
            .flatMap { it.interfaceAddresses }
            .mapNotNull { it.broadcast }
    } catch (e: Exception) { emptyList() }

    private fun localPrefixes(): List<String> =
        ipv4s().map { it.first.hostAddress!!.substringBeforeLast('.') }.distinct().take(2)

    /** Downloads the finished reel with the pairing cookie and puts it in the gallery (Movies/ReelLab). */
    private fun save(rawUrl: String, name: String) {
        val url = if (rawUrl.startsWith("http")) rawUrl else (base ?: return) + rawUrl
        if (Build.VERSION.SDK_INT < 29 &&
            checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            pendingSave = url to name
            askStorage.launch(Manifest.permission.WRITE_EXTERNAL_STORAGE)
            return
        }
        toast("Saving to your gallery...")
        val cookie = CookieManager.getInstance().getCookie(url)
        io.execute {
            val err = try {
                val c = URL(url).openConnection() as HttpURLConnection
                c.connectTimeout = 5000; c.readTimeout = 60000
                if (cookie != null) c.setRequestProperty("Cookie", cookie)
                if (c.responseCode != 200) throw Exception("the computer answered ${c.responseCode}")
                c.inputStream.use { input ->
                    if (Build.VERSION.SDK_INT >= 29) {
                        val v = ContentValues().apply {
                            put(MediaStore.Video.Media.DISPLAY_NAME, name)
                            put(MediaStore.Video.Media.MIME_TYPE, "video/mp4")
                            put(MediaStore.Video.Media.RELATIVE_PATH, Environment.DIRECTORY_MOVIES + "/ReelLab")
                            put(MediaStore.Video.Media.IS_PENDING, 1)
                        }
                        val uri = contentResolver.insert(MediaStore.Video.Media.EXTERNAL_CONTENT_URI, v)
                            ?: throw Exception("no storage")
                        contentResolver.openOutputStream(uri)!!.use { input.copyTo(it, 1 shl 16) }
                        v.clear(); v.put(MediaStore.Video.Media.IS_PENDING, 0)
                        contentResolver.update(uri, v, null, null)
                    } else {
                        @Suppress("DEPRECATION")
                        val dir = File(Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_MOVIES), "ReelLab")
                        dir.mkdirs()
                        val f = File(dir, name)
                        FileOutputStream(f).use { input.copyTo(it, 1 shl 16) }
                        @Suppress("DEPRECATION")
                        sendBroadcast(Intent(Intent.ACTION_MEDIA_SCANNER_SCAN_FILE, Uri.fromFile(f)))
                    }
                }
                c.disconnect()
                null
            } catch (e: Exception) { e.message ?: "unknown error" }
            main.post { toast(if (err == null) "Saved to Gallery › Movies › ReelLab" else "Couldn't save: $err") }
        }
    }

    private fun toast(m: String) = Toast.makeText(this, m, Toast.LENGTH_LONG).show()

    inner class Bridge {
        @JavascriptInterface fun discover() { io.execute { this@MainActivity.discover() } }
        @JavascriptInterface fun lastAddress(): String =
            prefs.getString("server", null)?.removePrefix("http://") ?: ""
        @JavascriptInterface fun connect(raw: String) {
            val url = normalise(raw)
            if (url == null) { main.post { web.evaluateJavascript("onError('That address doesn\\'t look right')", null) }; return }
            io.execute {
                val ok = hello(url) != null
                main.post {
                    if (ok) open(url)
                    else web.evaluateJavascript(
                        "onError(${JSONObject.quote("No ReelLab at $url. Check it's running and you're on the same Wi-Fi.")})", null)
                }
            }
        }
        @JavascriptInterface fun disconnect() {
            prefs.edit().remove("server").apply()
            main.post { showConnect(null) }
        }
        @JavascriptInterface fun save(url: String, name: String) { main.post { this@MainActivity.save(url, name) } }
        @JavascriptInterface fun version(): String = BuildConfig.VERSION_NAME

        /** Asks for video permission if needed, then answers with window.onAlbums(...). */
        @JavascriptInterface fun requestAlbums() {
            main.post { if (hasAnyVideoAccess()) sendAlbums() else askVideos.launch(videoPermissions) }
        }
        /** Uploads every video of one album; reports window.onAlbumProgress / onAlbumDone / onAlbumError. */
        @JavascriptInterface fun uploadAlbum(trip: String, bucketId: String) {
            val b = base ?: return
            albumCancel = false
            val cookie = CookieManager.getInstance().getCookie(b)
            io.execute {
                try {
                    var lastJs = 0L
                    val (sent, skipped) = albums.upload(b, cookie, trip, bucketId, { albumCancel }) { done, total, i, n ->
                        val now = System.currentTimeMillis()
                        if (now - lastJs > 250 || done == total) {
                            lastJs = now
                            val p = JSONObject().put("done", done).put("total", total).put("index", i).put("count", n)
                            main.post { js("onAlbumProgress", p) }
                        }
                    }
                    val r = JSONObject().put("sent", sent).put("skipped", skipped)
                    main.post { js("onAlbumDone", r) }
                } catch (e: Exception) {
                    val r = JSONObject().put("error", e.message ?: "upload failed")
                    main.post { js("onAlbumError", r) }
                }
            }
        }
        @JavascriptInterface fun cancelAlbum() { albumCancel = true }
    }

    private val LOADING = """<html><body style="background:#0b0b0c;color:#8d8d96;font:16px system-ui;display:flex;align-items:center;justify-content:center;height:90vh">Connecting to your computer...</body></html>"""
}
