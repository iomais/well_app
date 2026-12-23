package com.ummahwahida.wells

import org.json.JSONArray
import org.json.JSONObject
import java.net.HttpURLConnection
import java.net.Inet4Address
import java.net.NetworkInterface
import java.net.URL
import java.util.Collections
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit

/**
 * البحث عن الكمبيوتر اللي عليه البرنامج في نفس الشبكة.
 *
 * الهوت سبوت أو الراوتر بيدّي الكمبيوتر عنوان جديد كل ما الشبكة تتغير، فالعنوان اللي
 * المستخدم كتبه مرة بيبقى قديم. بدل ما يكتبه كل مرة، بنسأل كل عنوان في الشبكة المحلية:
 * إنت الكمبيوتر اللي عليه البرنامج؟ اللي يرد بالعلامة الصح بنرجّعه.
 *
 * HTTP عادي على الشبكة المحلية — مفيش أسماء ولا بث (broadcast)، عشان يشتغل على أي
 * شبكة، والهوت سبوت مش بيأثر عليه.
 */
object Discovery {

    /** أقصى وقت للبحث كله: بعد كده بنرجّع اللي لقيناه وخلاص. */
    private const val DEADLINE_MS = 7000L

    /** بيرجع {"found":["http://192.168.43.12:8000", ...]} */
    fun find(port: Int): String {
        val out = JSONArray()
        val nets = localNets()
        if (nets.isEmpty() || port <= 0) return JSONObject().put("found", out).toString()

        val hits = Collections.synchronizedList(ArrayList<String>())
        val pool = Executors.newFixedThreadPool(48)
        val start = System.currentTimeMillis()
        try {
            for (net in nets) {
                for (i in 1..254) {
                    val ip = net.first + i
                    if (ip == net.second) continue
                    pool.execute {
                        if (System.currentTimeMillis() - start > DEADLINE_MS) return@execute
                        if (isWells(ip, port) && !hits.contains("http://$ip:$port")) {
                            hits.add("http://$ip:$port")
                        }
                    }
                }
            }
            pool.shutdown()
            pool.awaitTermination(DEADLINE_MS + 1500L, TimeUnit.MILLISECONDS)
        } catch (e: Exception) {
            // أي فشل هنا معناه إننا ما لقيناش، ومش عايزين نوقف المزامنة بسببه
        } finally {
            try {
                pool.shutdownNow()
            } catch (e: Exception) {
            }
        }
        for (h in hits) out.put(h)
        return JSONObject().put("found", out).toString()
    }

    /** شبكات التليفون المحلية: أول تلات أرقام من كل عنوان + عنوان التليفون نفسه. */
    private fun localNets(): List<Pair<String, String>> {
        val res = ArrayList<Pair<String, String>>()
        try {
            for (nif in Collections.list(NetworkInterface.getNetworkInterfaces())) {
                if (!nif.isUp || nif.isLoopback) continue
                for (addr in Collections.list(nif.inetAddresses)) {
                    if (addr !is Inet4Address || addr.isLoopbackAddress) continue
                    val ip = addr.hostAddress ?: continue
                    if (!ip.startsWith("192.168.") && !ip.startsWith("10.") &&
                        !ip.startsWith("172.") && !ip.startsWith("169.254.")) continue
                    val parts = ip.split(".")
                    if (parts.size != 4) continue
                    val prefix = parts[0] + "." + parts[1] + "." + parts[2] + "."
                    if (res.none { it.first == prefix }) res.add(prefix to ip)
                }
            }
        } catch (e: Exception) {
        }
        return res
    }

    /** الكمبيوتر بيرد على /api/sync/ping بعلامة البرنامج، من غير أي بيانات. */
    private fun isWells(ip: String, port: Int): Boolean {
        var con: HttpURLConnection? = null
        return try {
            con = URL("http://$ip:$port/api/sync/ping").openConnection() as HttpURLConnection
            con.connectTimeout = 220
            con.readTimeout = 220
            con.requestMethod = "GET"
            con.useCaches = false
            if (con.responseCode != 200) return false
            val body = con.inputStream.bufferedReader().use { it.readText() }
            body.contains("\"wells\"")
        } catch (e: Exception) {
            false
        } finally {
            try {
                con?.disconnect()
            } catch (e: Exception) {
            }
        }
    }
}
