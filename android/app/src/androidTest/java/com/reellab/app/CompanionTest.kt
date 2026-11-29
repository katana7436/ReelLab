package com.reellab.app

import androidx.test.core.app.ActivityScenario
import androidx.test.ext.junit.runners.AndroidJUnit4
import androidx.test.platform.app.InstrumentationRegistry
import org.junit.Assert.assertTrue
import org.junit.Test
import org.junit.runner.RunWith
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

/**
 * End-to-end on an emulator, against a real companion.py running on the CI host (10.0.2.2 from the emulator).
 * CI passes the host's PIN as the "pin" instrumentation argument.
 */
@RunWith(AndroidJUnit4::class)
class CompanionTest {
    @get:org.junit.Rule
    val videos: androidx.test.rule.GrantPermissionRule =
        if (android.os.Build.VERSION.SDK_INT >= 33) androidx.test.rule.GrantPermissionRule.grant(android.Manifest.permission.READ_MEDIA_VIDEO)
        else androidx.test.rule.GrantPermissionRule.grant(android.Manifest.permission.READ_EXTERNAL_STORAGE)

    private val host = "http://10.0.2.2:8770"
    private val pin: String = InstrumentationRegistry.getArguments().getString("pin") ?: "123456"

    private fun <T> onMain(s: ActivityScenario<MainActivity>, f: (MainActivity) -> T): T {
        var r: Any? = null
        s.onActivity { r = f(it) }
        @Suppress("UNCHECKED_CAST") return r as T
    }

    private fun js(s: ActivityScenario<MainActivity>, code: String): String {
        val latch = CountDownLatch(1)
        var out = ""
        s.onActivity { it.web.evaluateJavascript(code) { v -> out = v ?: ""; latch.countDown() } }
        latch.await(10, TimeUnit.SECONDS)
        return out.trim('"')
    }

    private fun waitFor(what: String, secs: Int, cond: () -> Boolean) {
        val end = System.currentTimeMillis() + secs * 1000
        while (System.currentTimeMillis() < end) {
            if (cond()) return
            Thread.sleep(300)
        }
        throw AssertionError("timed out waiting for $what")
    }

    @Test
    fun findsPcPairsAndOpensHome() {
        // fresh install state: no saved computer
        InstrumentationRegistry.getInstrumentation().targetContext
            .getSharedPreferences("reellab", 0).edit().clear().commit()
        val s = ActivityScenario.launch(MainActivity::class.java)

        waitFor("connect page", 15) { onMain(s) { it.web.url } == MainActivity.CONNECT_PAGE }

        // discovery: broadcasts don't cross the emulator NAT, so this exercises the subnet-scan fallback
        waitFor("discovery to list the host", 40) { js(s, "document.getElementById('list').innerText").contains("10.0.2.2") }

        js(s, "ReelLabApp.connect('10.0.2.2')")       // no port typed: the app must add :8770
        waitFor("companion UI", 15) { (onMain(s) { it.web.url } ?: "").startsWith(host) }
        waitFor("pair screen", 15) { js(s, "(document.querySelector('.screen.on')||{}).id") == "s-pair" }

        js(s, "var i=document.getElementById('pinIn'); i.value='$pin'; i.dispatchEvent(new Event('input'))")
        waitFor("home screen after pairing", 15) { js(s, "(document.querySelector('.screen.on')||{}).id") == "s-home" }
        assertTrue("change-computer button shown in the app",
            js(s, "document.getElementById('pcBtn').style.display") != "none")
        assertTrue("paired cookie works", js(s, "fetch('/api/hello').then(r=>r.json()).then(j=>window._p=j.paired); 1").isNotEmpty())
        waitFor("paired=true", 10) { js(s, "String(window._p)") == "true" }

        // relaunch: the saved computer opens straight to home, no PIN again
        s.close()
        val s2 = ActivityScenario.launch(MainActivity::class.java)
        waitFor("auto-reconnect", 20) { (onMain(s2) { it.web.url } ?: "").startsWith(host) }
        waitFor("home again", 15) { js(s2, "(document.querySelector('.screen.on')||{}).id") == "s-home" }

        // a link shared from Instagram lands in the New reel form
        js(s2, "window.reellabShare('https://www.instagram.com/reel/TEST/')")
        waitFor("shared link in form", 10) { js(s2, "document.getElementById('link').value").contains("/reel/TEST/") }

        // ---- whole album: two videos in "ReelLabTestAlbum" go to the PC; sending again skips them ----
        val ctx = InstrumentationRegistry.getInstrumentation().targetContext
        val assets = InstrumentationRegistry.getInstrumentation().context.assets
        for (n in listOf("album_a.mp4", "album_b.mp4")) {
            val v = android.content.ContentValues().apply {
                put(android.provider.MediaStore.Video.Media.DISPLAY_NAME, n)
                put(android.provider.MediaStore.Video.Media.MIME_TYPE, "video/mp4")
                put(android.provider.MediaStore.Video.Media.RELATIVE_PATH, "Movies/ReelLabTestAlbum")
            }
            val uri = ctx.contentResolver.insert(android.provider.MediaStore.Video.Media.EXTERNAL_CONTENT_URI, v)!!
            ctx.contentResolver.openOutputStream(uri)!!.use { out -> assets.open(n).use { it.copyTo(out) } }
        }
        assertTrue("album button shown in the app", js(s2, "go('#new'); 1").isNotEmpty())
        waitFor("album button", 10) { js(s2, "document.getElementById('albumBtn').style.display") == "flex" }
        js(s2, "window._alb=null; window.onAlbumsOrig=window.onAlbums; window.onAlbums=r=>{window._alb=r; window.onAlbumsOrig(r)}; openAlbums(); 1")
        waitFor("album list", 20) { js(s2, "JSON.stringify((window._alb&&window._alb.albums||[]).map(a=>a.name+':'+a.count))").contains("ReelLabTestAlbum:2") }
        val id = js(s2, "window._alb.albums.find(a=>a.name==='ReelLabTestAlbum').id")
        js(s2, "window._up=null; window.onAlbumDone=r=>window._up='done:'+r.sent+':'+r.skipped; window.onAlbumError=r=>window._up='error:'+r.error; ReelLabApp.uploadAlbum('albumtest','$id'); 1")
        waitFor("album upload", 60) { js(s2, "String(window._up)").startsWith("done") || js(s2, "String(window._up)").startsWith("error") }
        assertTrue("album upload: " + js(s2, "String(window._up)"), js(s2, "String(window._up)") == "done:2:0")
        js(s2, "fetch('/api/reels').then(r=>r.json()).then(j=>window._n=(j.reels.find(x=>x.trip==='albumtest')||{}).clips); 1")
        waitFor("PC has the 2 album videos", 10) { js(s2, "String(window._n)") == "2" }
        js(s2, "window._up=null; ReelLabApp.uploadAlbum('albumtest','$id'); 1")
        waitFor("second album upload", 30) { js(s2, "String(window._up)") != "null" }
        assertTrue("re-sending skips: " + js(s2, "String(window._up)"), js(s2, "String(window._up)") == "done:0:2")
        s2.close()
    }
}
