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
        s2.close()
    }
}
