package com.ummahwahida.wells

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.content.pm.PackageManager
import android.location.Location
import android.location.LocationListener
import android.location.LocationManager
import android.os.Looper
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.content.Context
import android.print.PrintManager
import android.widget.Toast
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.JsResult
import android.webkit.WebChromeClient
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import org.json.JSONObject

/**
 * الشاشة الوحيدة في المرحلة الأولى: WebView بيحمّل صفحات التطبيق من assets
 * (مفيش نت خالص)، والبيانات بتتقرأ من نسخة wells.db المحلية عن طريق الجسر.
 */
class MainActivity : Activity() {

    private companion object {
        const val REQ_RESTORE = 4711
        const val REQ_BACKUP = 4712
        const val REQ_LOCATION = 4713
    }

    private lateinit var web: WebView

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)

        WellsDb.ensure(this)

        web = WebView(this).apply {
            layoutParams = ViewGroup.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT,
                ViewGroup.LayoutParams.MATCH_PARENT
            )
            setBackgroundColor(Color.parseColor("#F4F6F5"))
            settings.javaScriptEnabled = true
            settings.domStorageEnabled = true
            settings.allowFileAccess = true
            // الصفحات محلية (file://) والمزامنة بتروح للسيرفر، فالمتصفح محتاج سماح الوصول للشبكة
            @Suppress("DEPRECATION")
            settings.allowUniversalAccessFromFileURLs = true
            webViewClient = object : WebViewClient() {
                override fun shouldOverrideUrlLoading(view: WebView?, request: WebResourceRequest?): Boolean {
                    val url = request?.url?.toString() ?: return false
                    return !url.startsWith("file://") && openOutside(url)
                }

                @Deprecated("Deprecated in Java")
                override fun shouldOverrideUrlLoading(view: WebView?, url: String?): Boolean {
                    if (url == null || url.startsWith("file://")) return false
                    return openOutside(url)
                }
            }
            addJavascriptInterface(Bridge(), "AndroidData")

            // لازم WebChromeClient عشان confirm() و alert() يشتغلوا.
            // من غيره الـWebView بيرجّع false من غير ما يعرض أي حاجة، وأي زرار
            // معتمد عليهم (زي «رفع كل البيانات») بيبقى من غير أي أثر.
            webChromeClient = object : WebChromeClient() {
                override fun onJsAlert(view: WebView?, url: String?, message: String?, result: JsResult?): Boolean {
                    if (message == null || result == null) return false
                    AlertDialog.Builder(this@MainActivity)
                        .setMessage(message)
                        .setPositiveButton("حسنًا") { _, _ -> result.confirm() }
                        .setOnCancelListener { result.cancel() }
                        .show()
                    return true
                }

                override fun onJsConfirm(view: WebView?, url: String?, message: String?, result: JsResult?): Boolean {
                    if (message == null || result == null) return false
                    AlertDialog.Builder(this@MainActivity)
                        .setMessage(message)
                        .setPositiveButton("موافق") { _, _ -> result.confirm() }
                        .setNegativeButton("إلغاء") { _, _ -> result.cancel() }
                        .setOnCancelListener { result.cancel() }
                        .show()
                    return true
                }
            }

            loadUrl("file:///android_asset/index.html")
        }
        setContentView(web)

        // زر الرجوع: يقفل أي نافذة مفتوحة الأول (السجل/الإعدادات/الفورم)، وبعد كده يخرج
    }

    /** زر الرجوع: لو فيه نافذة مفتوحة في الصفحة تتقفل، وإلا يخرج من التطبيق. */
    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        web.evaluateJavascript("(function(){try{return backPressed();}catch(e){return '0';}})()") { res ->
            if (res == null || !res.contains("1")) finish()
        }
    }

    /** أي لينك جوه الصفحة (خريطة جوجل، رقم تليفون) بيتفتح بره التطبيق. */
    private fun openOutside(url: String): Boolean = try {
        startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)))
        true
    } catch (e: Exception) {
        false
    }

    /** الجسر اللي صفحة الويب بتقرأ منه البيانات وبتكتب فيها. */
    inner class Bridge {

        private fun safe(block: () -> String): String = try {
            block()
        } catch (e: Exception) {
            JSONObject().put("error", e.message ?: "خطأ").toString()
        }

        // ---------- الآبار ----------
        @JavascriptInterface
        fun wells(): String = safe { WellsDb.wellsJson(this@MainActivity) }

        @JavascriptInterface
        fun save(json: String): String = safe { WellsDb.save(this@MainActivity, json) }

        // ---------- الطباعة ----------
        // الجافاسكريبت بتبعت HTML الجدول جاهز، وبنطبعه بنافذة الطباعة بتاعة أندرويد
        // عن طريق WebView مستخفي عشان الورقة تطلع بنفس الشكل بالظبط.
        @JavascriptInterface
        fun printHtml(html: String): String = safe {
            runOnUiThread {
                val wv = WebView(this@MainActivity)
                wv.settings.javaScriptEnabled = false
                wv.webViewClient = object : WebViewClient() {
                    override fun onPageFinished(view: WebView?, url: String?) {
                        try {
                            val pm = getSystemService(Context.PRINT_SERVICE) as PrintManager
                            val adapter = view?.createPrintDocumentAdapter("آبار مؤسسة أمة واحدة")
                            if (adapter != null) pm.print("آبار مؤسسة أمة واحدة", adapter, null)
                        } catch (e: Exception) {
                            Toast.makeText(this@MainActivity, "تعذّرت الطباعة: " + (e.message ?: ""), Toast.LENGTH_LONG).show()
                        }
                    }
                }
                wv.loadDataWithBaseURL(null, html, "text/html", "utf-8", null)
            }
            "ok"
        }

        // ---------- المخزن ----------
        @JavascriptInterface
        fun inv(): String = safe { WellsDb.invJson(this@MainActivity) }

        @JavascriptInterface
        fun invPrice(json: String): String = safe { WellsDb.invPrice(this@MainActivity, json) }

        @JavascriptInterface
        fun invPurchase(json: String): String = safe { WellsDb.invPurchase(this@MainActivity, json) }

        @JavascriptInterface
        fun invIssue(json: String): String = safe { WellsDb.invIssue(this@MainActivity, json) }

        // ---------- المزامنة ----------
        @JavascriptInterface
        fun syncSnapshot(): String = safe { Sync.snapshot(this@MainActivity) }

        /** البحث عن الكمبيوتر في الشبكة (عنوانه بيتغير مع الهوت سبوت). بيرجع {"found":[...]} */
        @JavascriptInterface
        fun discoverHost(port: Int): String = safe { Discovery.find(port) }

        @JavascriptInterface
        fun deleteRow(json: String): String = safe { WellsDb.deleteRow(this@MainActivity, json) }

        @JavascriptInterface
        fun deletedDone(json: String): String = safe { WellsDb.deletedDone(this@MainActivity, json) }

        @JavascriptInterface
        fun syncApply(json: String): String = safe { Sync.apply(this@MainActivity, json) }

        @JavascriptInterface
        fun syncRemap(json: String): String = safe { Sync.remap(this@MainActivity, json) }

        @JavascriptInterface
        fun syncFill(json: String): String = safe { Sync.fill(this@MainActivity, json) }

        @JavascriptInterface
        fun syncSet(json: String): String = safe { WellsDb.setFields(this@MainActivity, json) }

        @JavascriptInterface
        fun syncLog(json: String): String = safe { Sync.logAdd(this@MainActivity, json) }

        @JavascriptInterface
        fun syncLogTail(): String = safe { Sync.logTail(this@MainActivity) }

        // ---------- قائمة الانتظار ----------
        @JavascriptInterface
        fun waitlist(): String = safe { WellsDb.waitJson(this@MainActivity) }

        @JavascriptInterface
        fun waitAdd(json: String): String = safe { WellsDb.waitAdd(this@MainActivity, json) }

        @JavascriptInterface
        fun waitConvert(json: String): String = safe { WellsDb.waitConvert(this@MainActivity, json) }

        // ---------- الموقع (علامة «مكاني») ----------
        @JavascriptInterface
        fun askLocation(): String {
            runOnUiThread { startLocation() }
            return JSONObject().put("ok", true).toString()
        }

        // ---------- النسخة الاحتياطية والاسترجاع ----------
        @JavascriptInterface
        fun backup(): String {
            runOnUiThread { pickBackupTarget() }
            return JSONObject().put("ok", true).toString()
        }

        @JavascriptInterface
        fun recovery(): String {
            runOnUiThread { pickBackupFile() }
            return JSONObject().put("ok", true).toString()
        }
    }

    // ===================== الموقع =====================
    // بيقرأ الموقع من الجهاز (GPS أو شبكة) ويبعته للصفحة. مفيش أي تخزين ولا إرسال لأي سيرفر.

    private var gotFix = false

    private fun startLocation() {
        gotFix = false
        val fine = checkSelfPermission(Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val coarse = checkSelfPermission(Manifest.permission.ACCESS_COARSE_LOCATION) == PackageManager.PERMISSION_GRANTED
        if (!fine && !coarse) {
            requestPermissions(
                arrayOf(Manifest.permission.ACCESS_FINE_LOCATION, Manifest.permission.ACCESS_COARSE_LOCATION),
                REQ_LOCATION
            )
            return
        }
        fetchLocation()
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != REQ_LOCATION) return
        if (grantResults.any { it == PackageManager.PERMISSION_GRANTED }) fetchLocation()
        else deliverLocation(JSONObject().put("error", "permission").toString())
    }

    private fun fetchLocation() {
        val lm = getSystemService(LOCATION_SERVICE) as? LocationManager ?: run {
            deliverLocation(JSONObject().put("error", "noprovider").toString()); return
        }
        // آخر قراءة معروفة أولاً (بتبقى أسرع)
        val last = try {
            listOf(LocationManager.GPS_PROVIDER, LocationManager.NETWORK_PROVIDER)
                .mapNotNull { p -> try { lm.getLastKnownLocation(p) } catch (e: SecurityException) { null } }
                .maxByOrNull { it.time }
        } catch (e: Exception) { null }
        if (last != null) deliverLocation(fixJson(last))

        val provider = when {
            lm.isProviderEnabled(LocationManager.GPS_PROVIDER) -> LocationManager.GPS_PROVIDER
            lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER) -> LocationManager.NETWORK_PROVIDER
            else -> {
                if (last == null) deliverLocation(JSONObject().put("error", "gps_off").toString())
                return
            }
        }
        try {
            lm.requestSingleUpdate(provider, object : LocationListener {
                override fun onLocationChanged(location: Location) = deliverLocation(fixJson(location))
                override fun onProviderEnabled(provider: String) {}
                override fun onProviderDisabled(provider: String) {}
                @Deprecated("Deprecated in Java")
                override fun onStatusChanged(provider: String?, status: Int, extras: android.os.Bundle?) {}
            }, Looper.getMainLooper())
        } catch (e: SecurityException) {
            if (last == null) deliverLocation(JSONObject().put("error", "denied").toString())
        }
    }

    private fun fixJson(loc: Location): String = JSONObject()
        .put("lat", loc.latitude)
        .put("lng", loc.longitude)
        .put("acc", loc.accuracy.toDouble())
        .put("age", ((System.currentTimeMillis() - loc.time) / 1000).toInt())
        .toString()

    private fun deliverLocation(json: String) {
        if (gotFix) return
        gotFix = true
        runOnUiThread {
            web.evaluateJavascript("window.onMyLocation && window.onMyLocation($json);", null)
        }
    }

    /** المستخدم بيختار مكان وحفظ الملف بنفسه (مفيش صلاحيات تخزين). */
    private fun pickBackupTarget() {
        try {
            val i = Intent(Intent.ACTION_CREATE_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "application/json"
                putExtra(Intent.EXTRA_TITLE, Backup.suggestName())
            }
            startActivityForResult(i, REQ_BACKUP)
        } catch (e: Exception) {
            Toast.makeText(this, "مش قادر أفتح ملفات الموبايل", Toast.LENGTH_LONG).show()
        }
    }

    private fun pickBackupFile() {
        try {
            val i = Intent(Intent.ACTION_OPEN_DOCUMENT).apply {
                addCategory(Intent.CATEGORY_OPENABLE)
                type = "*/*"
            }
            startActivityForResult(i, REQ_RESTORE)
        } catch (e: Exception) {
            Toast.makeText(this, "مش قادر أفتح ملفات الموبايل", Toast.LENGTH_LONG).show()
        }
    }

    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK) return
        val uri = data?.data ?: return
        if (requestCode == REQ_BACKUP) {
            Thread {
                val msg = try {
                    val text = Backup.dumpText(this)
                    contentResolver.openOutputStream(uri)?.use { it.write(text.toByteArray()) }
                        ?: throw IllegalStateException("مش قادر أكتب الملف")
                    "تم حفظ النسخة الاحتياطية"
                } catch (e: Exception) {
                    "الحفظ ما تمّش: " + (e.message ?: "")
                }
                runOnUiThread { Toast.makeText(this, msg, Toast.LENGTH_LONG).show() }
            }.start()
            return
        }
        if (requestCode != REQ_RESTORE) return
        Thread {
            val msg = try {
                val text = contentResolver.openInputStream(uri)?.use { it.readBytes().toString(Charsets.UTF_8) }
                    ?: throw IllegalStateException("الملف فاضي")
                val res = JSONObject(Backup.restore(this, text))
                val c = res.optJSONObject("counts") ?: JSONObject()
                val before = res.optString("before")
                "تم الاسترجاع: ${c.optInt("wells")} بئر، ${c.optInt("waitlist")} سطر انتظار، " +
                    "${c.optInt("inventory")} صنف مخزن" +
                    (if (before.isNotEmpty()) " — نسخة الداتا القديمة محفوظة جوه التطبيق: $before" else "")
            } catch (e: Exception) {
                "الاسترجاع ما تمّش: " + (e.message ?: "")
            }
            runOnUiThread {
                Toast.makeText(this, msg, Toast.LENGTH_LONG).show()
                if (msg.startsWith("تم")) web.reload()
            }
        }.start()
    }

    override fun onDestroy() {
        web.destroy()
        super.onDestroy()
    }
}
