package com.ummahwahida.wells

import android.content.Context
import android.database.Cursor
import android.database.sqlite.SQLiteDatabase
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * النسخة الاحتياطية والاسترجاع — صيغة واحدة مع الموقع (format 2):
 *
 *   {"app":"wells","format":2,"source":"android","generated_at":"...",
 *    "counts":{"wells":57,...},
 *    "data":{"wells":[...],"waitlist":[...],"inventory":[...],
 *            "purchases":[{...,"items":[...]}],"issues":[{...,"items":[...]}]}}
 *
 * يعني أي ملف بيتعمل من التطبيق يترجع على الموقع، وأي ملف بيتعمل من الموقع
 * يترجع على التطبيق. وبنقبل كمان النسخ القديمة: نسخ الموقع القديمة (عندها data)
 * ونسخ التطبيق القديمة (جداول مسطّحة: wells / inv_items / inv_purchases ...).
 *
 * الاسترجاع بيتنفّذ جوه معاملة واحدة: يا كله يا ولا حاجة. وقبل ما نلمس الداتا
 * بنحفظ نسخة أمان من الوضع الحالي جوه التطبيق.
 */
object Backup {

    const val FORMAT = 2
    private const val KEEP_SAFETY = 10          // عدد نسخ الأمان اللي بنحتفظ بيها

    private val TABLES = listOf(
        "wells", "waitlist", "inv_items", "inv_purchases", "inv_purchase_items",
        "inv_issues", "inv_issue_items"
    )

    // نفس أعمدة الموقع (id مش منها)
    private val WELL_FIELDS = listOf(
        "imam", "village", "area", "well_name", "well_no", "imam_phone", "location",
        "cycle", "start_date", "open_date", "depth", "last_visit", "deputy_phone",
        "mayor_phone", "notes"
    )
    private val WAIT_FIELDS = listOf(
        "village", "area", "visit_date", "visited_by", "imam", "imam_phone",
        "guide_name", "guide_phone", "priority", "notes", "well_id", "converted_at"
    )
    private val ITEM_FIELDS = listOf("name_ar", "name_en", "unit", "qty_per_well", "price", "stock")
    private val PUR_FIELDS = listOf("date", "kind", "wells_count", "supplier", "note", "total_cost")
    private val ISS_FIELDS = listOf("well_id", "contractor", "date", "org_cost")
    private val PUR_ITEM_FIELDS = listOf("item_id", "name_ar", "unit", "qty", "cost")
    private val ISS_ITEM_FIELDS = listOf("item_id", "name_ar", "name_en", "unit", "qty", "source", "cost")

    private fun dbFile(ctx: Context): File = WellsDb.localFile(ctx)

    private fun now(): String = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(Date())

    private fun cell(c: Cursor, i: Int): Any? = when (c.getType(i)) {
        Cursor.FIELD_TYPE_NULL -> null
        Cursor.FIELD_TYPE_INTEGER -> c.getLong(i)
        Cursor.FIELD_TYPE_FLOAT -> c.getDouble(i)
        else -> c.getString(i) ?: ""
    }

    private fun putCell(o: JSONObject, k: String, v: Any?) {
        o.put(k, v ?: JSONObject.NULL)
    }

    // ======================= الحفظ =======================

    /** كل الداتا كـJSON بالصيغة الموحّدة. */
    fun dump(ctx: Context): JSONObject {
        WellsDb.ensure(ctx)
        val data = JSONObject()
        val counts = JSONObject()
        val db = SQLiteDatabase.openDatabase(dbFile(ctx).path, null, SQLiteDatabase.OPEN_READONLY)
        db.use { d ->
            val wells = JSONArray()
            d.rawQuery("SELECT id,${WELL_FIELDS.joinToString(",")} FROM wells ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val o = JSONObject().put("id", c.getLong(0))
                    WELL_FIELDS.forEachIndexed { i, k -> putCell(o, k, cell(c, i + 1)) }
                    wells.put(o)
                }
            }
            val wait = JSONArray()
            d.rawQuery("SELECT id,${WAIT_FIELDS.joinToString(",")} FROM waitlist ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val o = JSONObject().put("id", c.getLong(0))
                    WAIT_FIELDS.forEachIndexed { i, k -> putCell(o, k, cell(c, i + 1)) }
                    wait.put(o)
                }
            }
            val items = JSONArray()
            d.rawQuery("SELECT id,${ITEM_FIELDS.joinToString(",")} FROM inv_items ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val o = JSONObject().put("id", c.getLong(0))
                    ITEM_FIELDS.forEachIndexed { i, k -> putCell(o, k, cell(c, i + 1)) }
                    items.put(o)
                }
            }
            val pur = JSONArray()
            d.rawQuery("SELECT id,${PUR_FIELDS.joinToString(",")} FROM inv_purchases ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val o = JSONObject().put("id", c.getLong(0))
                    PUR_FIELDS.forEachIndexed { i, k -> putCell(o, k, cell(c, i + 1)) }
                    val lines = JSONArray()
                    d.rawQuery(
                        "SELECT ${PUR_ITEM_FIELDS.joinToString(",")} FROM inv_purchase_items " +
                            "WHERE purchase_id=? ORDER BY id", arrayOf(o.getLong("id").toString())
                    ).use { c2 ->
                        while (c2.moveToNext()) {
                            val ln = JSONObject()
                            PUR_ITEM_FIELDS.forEachIndexed { i, k -> putCell(ln, k, cell(c2, i)) }
                            lines.put(ln)
                        }
                    }
                    o.put("items", lines)
                    pur.put(o)
                }
            }
            val iss = JSONArray()
            d.rawQuery("SELECT id,${ISS_FIELDS.joinToString(",")} FROM inv_issues ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val o = JSONObject().put("id", c.getLong(0))
                    ISS_FIELDS.forEachIndexed { i, k -> putCell(o, k, cell(c, i + 1)) }
                    val lines = JSONArray()
                    d.rawQuery(
                        "SELECT ${ISS_ITEM_FIELDS.joinToString(",")} FROM inv_issue_items " +
                            "WHERE issue_id=? ORDER BY id", arrayOf(o.getLong("id").toString())
                    ).use { c2 ->
                        while (c2.moveToNext()) {
                            val ln = JSONObject()
                            ISS_ITEM_FIELDS.forEachIndexed { i, k -> putCell(ln, k, cell(c2, i)) }
                            lines.put(ln)
                        }
                    }
                    o.put("items", lines)
                    iss.put(o)
                }
            }
            data.put("wells", wells).put("waitlist", wait).put("inventory", items)
                .put("purchases", pur).put("issues", iss)
            counts.put("wells", wells.length()).put("waitlist", wait.length())
                .put("inventory", items.length()).put("purchases", pur.length())
                .put("issues", iss.length())
        }
        return JSONObject()
            .put("app", "wells")
            .put("format", FORMAT)
            .put("source", "android")
            .put("generated_at", now())
            .put("counts", counts)
            .put("data", data)
    }

    /** اسم مقترح للملف اللي هيحفظه المستخدم. */
    fun suggestName(): String =
        "wells-backup-" + SimpleDateFormat("yyyyMMdd-HHmm", Locale.US).format(Date()) + ".json"

    /** نص النسخة كامل، بيتكتب في المكان اللي المستخدم يختاره من ملفات الموبايل. */
    fun dumpText(ctx: Context): String = dump(ctx).toString(2)

    // ======================= الاسترجاع =======================

    /** يحوّل أي صيغة (جديدة أو قديمة، موقع أو تطبيق) للشكل الموحّد، أو null لو مش مفهومة. */
    private fun canonical(root: JSONObject): JSONObject? {
        val data = root.optJSONObject("data")
        if (data != null && data.optJSONArray("wells") != null) {
            // صيغة الموقع (الجديدة) ونسخ الموقع القديمة
            return JSONObject()
                .put("wells", data.optJSONArray("wells") ?: JSONArray())
                .put("waitlist", data.optJSONArray("waitlist") ?: JSONArray())
                .put("inventory", data.optJSONArray("inventory") ?: JSONArray())
                .put("purchases", data.optJSONArray("purchases") ?: JSONArray())
                .put("issues", data.optJSONArray("issues") ?: JSONArray())
        }
        if (root.optJSONArray("wells") == null) return null
        // صيغة التطبيق القديمة: جداول مسطّحة
        val pi = root.optJSONArray("inv_purchase_items") ?: JSONArray()
        val ii = root.optJSONArray("inv_issue_items") ?: JSONArray()
        val purIn = root.optJSONArray("inv_purchases") ?: root.optJSONArray("purchases") ?: JSONArray()
        val issIn = root.optJSONArray("inv_issues") ?: root.optJSONArray("issues") ?: JSONArray()
        val invIn = root.optJSONArray("inv_items") ?: root.optJSONArray("inventory") ?: JSONArray()

        val pur = JSONArray()
        for (i in 0 until purIn.length()) {
            val o = JSONObject(purIn.getJSONObject(i).toString())
            if (o.optJSONArray("items") == null) o.put("items", filterBy(pi, "purchase_id", o.optLong("id", 0)))
            pur.put(o)
        }
        val iss = JSONArray()
        for (i in 0 until issIn.length()) {
            val o = JSONObject(issIn.getJSONObject(i).toString())
            if (o.optJSONArray("items") == null) o.put("items", filterBy(ii, "issue_id", o.optLong("id", 0)))
            iss.put(o)
        }
        return JSONObject()
            .put("wells", root.optJSONArray("wells") ?: JSONArray())
            .put("waitlist", root.optJSONArray("waitlist") ?: JSONArray())
            .put("inventory", invIn)
            .put("purchases", pur)
            .put("issues", iss)
    }

    private fun filterBy(arr: JSONArray, key: String, value: Long): JSONArray {
        val out = JSONArray()
        for (i in 0 until arr.length()) {
            val o = arr.optJSONObject(i) ?: continue
            if (o.optLong(key, -1) == value) out.put(o)
        }
        return out
    }

    /** أعمدة أسماء الأعلام: بتتحول كابيتال وقت الاسترجاع (العربي مش بيتأثر). */
    private val UP_COLS = setOf("imam", "village", "area", "well_name", "visited_by", "guide_name")

    private fun tableColumns(d: SQLiteDatabase): Map<String, List<String>> {
        val out = HashMap<String, List<String>>()
        for (t in TABLES) {
            val cols = ArrayList<String>()
            d.rawQuery("PRAGMA table_info($t)", null).use { c ->
                while (c.moveToNext()) cols.add(c.getString(1))
            }
            out[t] = cols
        }
        return out
    }

    /** بيدخل صف واحد، وبياخد الأعمدة اللي موجودة في الجدول بس (لو النسخة فيها عمود زيادة). */
    private fun insertRow(d: SQLiteDatabase, table: String, row: JSONObject, cols: List<String>): Boolean {
        val use = cols.filter { row.has(it) }
        if (use.isEmpty()) return false
        val sql = "INSERT OR REPLACE INTO $table (${use.joinToString(",")}) VALUES (" +
            use.joinToString(",") { "?" } + ")"
        // النص "null" في أي نسخة قديمة بيتحول لفاضي (NULL) وقت الاسترجاع
        val args = use.map { k ->
            if (row.isNull(k)) null
            else row.get(k).let { v ->
                if (v is String && v.trim().equals("null", true)) null
                else if (v is String && UP_COLS.contains(k)) v.uppercase() else v
            }
        }.toTypedArray()
        d.execSQL(sql, args)
        return true
    }

    private fun lastId(d: SQLiteDatabase): Long =
        d.rawQuery("SELECT last_insert_rowid()", null).use { c -> if (c.moveToNext()) c.getLong(0) else 0L }

    /** نسخة أمان من الوضع الحالي جوه التطبيق. بترجّع اسم الملف أو "". */
    private fun saveSafety(ctx: Context): String {
        return try {
            val dir = File(ctx.filesDir, "backups")
            dir.mkdirs()
            val name = "before-restore-" + SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(Date()) + ".json"
            File(dir, name).writeText(dumpText(ctx), Charsets.UTF_8)
            val olds = dir.listFiles { f -> f.isFile && f.name.startsWith("before-restore-") }
                ?.sortedBy { it.name } ?: emptyList()
            olds.dropLast(KEEP_SAFETY).forEach { it.delete() }
            name
        } catch (e: Exception) {
            ""
        }
    }

    /** يسترجع من نص الملف. معاملة واحدة: يا كله يا ولا حاجة. */
    fun restore(ctx: Context, text: String): String {
        val root = JSONObject(text)
        val data = canonical(root)
            ?: throw IllegalArgumentException("الملف مش نسخة احتياطية مفهومة — لا من الموقع ولا من التطبيق")
        val wells = data.optJSONArray("wells") ?: JSONArray()
        if (wells.length() == 0) {
            throw IllegalArgumentException("النسخة فيها صفر بئر — مش هستبدل الداتا بملف فاضي")
        }
        WellsDb.ensure(ctx)
        val safety = saveSafety(ctx)      // قبل أي حذف
        val db = SQLiteDatabase.openDatabase(dbFile(ctx).path, null, SQLiteDatabase.OPEN_READWRITE)
        val counts = JSONObject()
        db.use { d ->
            val colsOf = tableColumns(d)
            d.beginTransaction()
            try {
                for (t in TABLES) d.execSQL("DELETE FROM $t")

                var nWells = 0
                for (i in 0 until wells.length()) {
                    val row = wells.optJSONObject(i) ?: continue
                    if (insertRow(d, "wells", row, colsOf["wells"] ?: emptyList())) nWells++
                }
                counts.put("wells", nWells)

                val wait = data.optJSONArray("waitlist") ?: JSONArray()
                var nWait = 0
                for (i in 0 until wait.length()) {
                    val row = wait.optJSONObject(i) ?: continue
                    if (insertRow(d, "waitlist", row, colsOf["waitlist"] ?: emptyList())) nWait++
                }
                counts.put("waitlist", nWait)

                val items = data.optJSONArray("inventory") ?: JSONArray()
                var nItems = 0
                for (i in 0 until items.length()) {
                    val row = items.optJSONObject(i) ?: continue
                    if (insertRow(d, "inv_items", row, colsOf["inv_items"] ?: emptyList())) nItems++
                }
                counts.put("inventory", nItems)

                val pur = data.optJSONArray("purchases") ?: JSONArray()
                var nPur = 0
                for (i in 0 until pur.length()) {
                    val row = pur.optJSONObject(i) ?: continue
                    if (!insertRow(d, "inv_purchases", row, colsOf["inv_purchases"] ?: emptyList())) continue
                    val pid = lastId(d)
                    nPur++
                    val lines = row.optJSONArray("items") ?: JSONArray()
                    for (j in 0 until lines.length()) {
                        val ln = lines.optJSONObject(j) ?: continue
                        val withParent = JSONObject(ln.toString()).put("purchase_id", pid)
                        insertRow(d, "inv_purchase_items", withParent, colsOf["inv_purchase_items"] ?: emptyList())
                    }
                }
                counts.put("purchases", nPur)

                val iss = data.optJSONArray("issues") ?: JSONArray()
                var nIss = 0
                for (i in 0 until iss.length()) {
                    val row = iss.optJSONObject(i) ?: continue
                    if (!insertRow(d, "inv_issues", row, colsOf["inv_issues"] ?: emptyList())) continue
                    val iid = lastId(d)
                    nIss++
                    val lines = row.optJSONArray("items") ?: JSONArray()
                    for (j in 0 until lines.length()) {
                        val ln = lines.optJSONObject(j) ?: continue
                        val withParent = JSONObject(ln.toString()).put("issue_id", iid)
                        insertRow(d, "inv_issue_items", withParent, colsOf["inv_issue_items"] ?: emptyList())
                    }
                }
                counts.put("issues", nIss)

                d.setTransactionSuccessful()
            } catch (e: Exception) {
                throw IllegalStateException("الاسترجاع فشل ورجع زي ما كان: " + (e.message ?: ""))
            } finally {
                d.endTransaction()
            }
        }
        return JSONObject().put("ok", true).put("counts", counts).put("before", safety).toString()
    }
}
