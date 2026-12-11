package com.ummahwahida.wells

import android.app.Activity
import android.content.Intent
import android.graphics.Color
import android.net.Uri
import android.os.Bundle
import android.widget.Toast
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import org.json.JSONObject

/**
 * الشاشة الوحيدة في المرحلة الأولى: WebView بيحمّل صفحات التطبيق من assets
 * (مفيش نت خالص)، والبيانات بتتقرأ من نسخة wells.db المحلية عن طريق الجسر.
 */
class MainActivity : Activity() {

    private companion object { const val REQ_RESTORE = 4711; const val REQ_BACKUP = 4712 }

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
            loadUrl("file:///android_asset/index.html")
        }
        setContentView(web)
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

        @JavascriptInterface
        fun syncApply(json: String): String = safe { Sync.apply(this@MainActivity, json) }

        @JavascriptInterface
        fun syncRemap(json: String): String = safe { Sync.remap(this@MainActivity, json) }

        // ---------- قائمة الانتظار ----------
        @JavascriptInterface
        fun waitlist(): String = safe { WellsDb.waitJson(this@MainActivity) }

        @JavascriptInterface
        fun waitAdd(json: String): String = safe { WellsDb.waitAdd(this@MainActivity, json) }

        @JavascriptInterface
        fun waitConvert(json: String): String = safe { WellsDb.waitConvert(this@MainActivity, json) }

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
                "تم الاسترجاع: ${res.optInt("rows")} صف"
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
