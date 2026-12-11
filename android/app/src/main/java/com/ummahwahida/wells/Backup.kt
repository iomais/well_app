package com.ummahwahida.wells

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * النسخة الاحتياطية والاسترجاع: ملف JSON فيه كل جداول الموبايل.
 * الاسترجاع بيتنفّذ جوه معاملة واحدة: لو أي صف فشل، كل حاجة بترجع زي ما كانت.
 */
object Backup {

    private val TABLES = listOf(
        "wells", "waitlist", "inv_items", "inv_purchases", "inv_purchase_items",
        "inv_issues", "inv_issue_items"
    )

    private fun dbFile(ctx: Context): File = WellsDb.localFile(ctx)

    /** كل الداتا كـJSON. */
    fun dump(ctx: Context): JSONObject {
        val db = SQLiteDatabase.openDatabase(dbFile(ctx).path, null, SQLiteDatabase.OPEN_READONLY)
        val out = JSONObject()
        out.put("app", "wells")
        out.put("at", SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(Date()))
        db.use { d ->
            for (t in TABLES) {
                val rows = JSONArray()
                d.rawQuery("SELECT * FROM $t", null).use { c ->
                    while (c.moveToNext()) {
                        val o = JSONObject()
                        for (i in 0 until c.columnCount) {
                            val k = c.getColumnName(i)
                            when (c.getType(i)) {
                                android.database.Cursor.FIELD_TYPE_NULL -> o.put(k, JSONObject.NULL)
                                android.database.Cursor.FIELD_TYPE_INTEGER -> o.put(k, c.getLong(i))
                                android.database.Cursor.FIELD_TYPE_FLOAT -> o.put(k, c.getDouble(i))
                                else -> o.put(k, c.getString(i) ?: "")
                            }
                        }
                        rows.put(o)
                    }
                }
                out.put(t, rows)
            }
        }
        return out
    }

    /** اسم مقترح للملف اللي هيحفظه المستخدم. */
    fun suggestName(): String =
        "wells-backup-" + SimpleDateFormat("yyyyMMdd-HHmm", Locale.US).format(Date()) + ".json"

    /** نص النسخة كامل، بيتكتب في المكان اللي المستخدم يختاره من ملفات الموبايل. */
    fun dumpText(ctx: Context): String = dump(ctx).toString(2)

    /** يسترجع من نص الملف. معاملة واحدة: يا كله يا ولا حاجة. */
    fun restore(ctx: Context, text: String): String {
        val root = JSONObject(text)
        val present = TABLES.filter { root.has(it) && root.optJSONArray(it) != null }
        if (present.isEmpty()) throw IllegalArgumentException("الملف مش نسخة احتياطية من التطبيق")
        WellsDb.ensure(ctx)
        val db = SQLiteDatabase.openDatabase(dbFile(ctx).path, null, SQLiteDatabase.OPEN_READWRITE)
        var inserted = 0
        db.use { d ->
            val colsOf = HashMap<String, List<String>>()
            for (t in TABLES) {
                val cols = ArrayList<String>()
                d.rawQuery("PRAGMA table_info($t)", null).use { c ->
                    while (c.moveToNext()) cols.add(c.getString(1))
                }
                colsOf[t] = cols
            }
            d.beginTransaction()
            try {
                for (t in TABLES) {
                    d.execSQL("DELETE FROM $t")
                }
                for (t in present) {
                    val arr = root.getJSONArray(t)
                    val cols = colsOf[t] ?: emptyList()
                    for (i in 0 until arr.length()) {
                        val row = arr.getJSONObject(i)
                        // بناخد الأعمدة الموجودة في الجدول بس (لو النسخة قديمة أو فيها عمود زيادة)
                        val use = cols.filter { row.has(it) }
                        if (use.isEmpty()) continue
                        val sql = "INSERT OR REPLACE INTO $t (${use.joinToString(",")}) VALUES (" +
                            use.joinToString(",") { "?" } + ")"
                        val args = use.map { k ->
                            val v = row.get(k)
                            if (v == JSONObject.NULL) null else v
                        }.toTypedArray()
                        d.execSQL(sql, args)
                        inserted++
                    }
                }
                d.setTransactionSuccessful()
            } catch (e: Exception) {
                throw IllegalStateException("الاسترجاع فشل ورجع زي ما كان: " + (e.message ?: ""))
            } finally {
                d.endTransaction()
            }
        }
        return JSONObject().put("ok", true).put("rows", inserted).toString()
    }
}
