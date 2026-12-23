package com.ummahwahida.wells

import android.content.Context
import android.database.sqlite.SQLiteDatabase
import org.json.JSONArray
import org.json.JSONObject

/**
 * جانب المزامنة في التطبيق: قراءة كل الصفوف بشكل موحّد، وتطبيق صفوف جاية من
 * السيرفر على القاعدة المحلية. النقل نفسه (فايربيز أو الموقع) في الواجهة (sync.js)،
 * فالتطبيق بيفضل شغال أوفلاين بالكامل لو مفيش نت.
 *
 * كل صف بيتعرف برقمه n (نفس رقم الصف في الموقع)، والحذف ناعم: deleted=true معناها
 * اتمسح، فبنمسحه محلياً.
 */
object Sync {

    private fun open(ctx: Context): SQLiteDatabase =
        SQLiteDatabase.openDatabase(WellsDb.ensure(ctx).path, null, SQLiteDatabase.OPEN_READWRITE)

    private val WELL_COLS = listOf(
        "imam", "village", "area", "well_name", "well_no", "imam_phone",
        "location", "cycle", "start_date", "open_date", "depth", "last_visit",
        "deputy_phone", "mayor_phone", "notes", "broken"
    )

    private fun put(o: JSONObject, k: String, v: Any?) {
        o.put(k, if (v == null) JSONObject.NULL else v)
    }

    /** نص من القاعدة المحلية وقت الرفع: النص "null" بيتبعت فاضي، مش كلمة null. */
    private fun putText(o: JSONObject, k: String, v: String?) {
        o.put(k, if (v == null || v.trim().equals("null", true)) JSONObject.NULL else v)
    }

    /** نص جاي من السيرفر: null أو النص "null" بيتحولوا لفاضي (مش بنخزّن كلمة null). */
    private fun str(o: JSONObject, k: String): String {
        if (o.isNull(k)) return ""
        val s = o.optString(k, "").trim()
        return if (s.equals("null", true)) "" else s
    }

    // ======================= قراءة محلية =======================

    /** كل الداتا المحلية بشكل مستندات السيرفر (n بدل id) — دي اللي بتتبعت. */
    fun snapshot(ctx: Context): String {
        val out = JSONObject()
        open(ctx).use { db ->

            val wells = JSONArray()
            db.rawQuery("SELECT id,${WELL_COLS.joinToString(",")} FROM wells ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val o = JSONObject().put("n", c.getInt(0))
                    WELL_COLS.forEachIndexed { i, k ->
                        val raw = c.getString(i + 1)
                        putText(o, k, if (k == "depth") WellsDb.numText(raw) else raw)
                    }
                    wells.put(o)
                }
            }

            val items = JSONArray()
            db.rawQuery("SELECT id,name_ar,name_en,unit,qty_per_well,price,stock FROM inv_items", null).use { c ->
                while (c.moveToNext()) items.put(
                    JSONObject().put("n", c.getInt(0)).put("name_ar", c.getString(1) ?: "")
                        .put("name_en", c.getString(2) ?: "").put("unit", c.getString(3) ?: "")
                        .put("qty_per_well", c.getDouble(4)).put("price", c.getDouble(5))
                        .put("stock", c.getDouble(6))
                )
            }

            val purch = JSONArray()
            db.rawQuery("SELECT id,date,kind,wells_count,supplier,note,total_cost FROM inv_purchases ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val p = JSONObject().put("n", c.getInt(0)).put("date", c.getString(1) ?: "")
                        .put("kind", c.getString(2) ?: "").put("wells_count", c.getInt(3))
                        .put("supplier", c.getString(4) ?: "").put("note", c.getString(5) ?: "")
                        .put("total_cost", c.getDouble(6))
                    val lines = JSONArray()
                    db.rawQuery("SELECT item_id,name_ar,unit,qty,cost FROM inv_purchase_items WHERE purchase_id=? ORDER BY id",
                        arrayOf(p.getInt("n").toString())).use { c2 ->
                        while (c2.moveToNext()) lines.put(
                            JSONObject().put("item_id", c2.getInt(0)).put("name_ar", c2.getString(1) ?: "")
                                .put("unit", c2.getString(2) ?: "").put("qty", c2.getDouble(3))
                                .put("cost", c2.getDouble(4))
                        )
                    }
                    p.put("items", lines)
                    purch.put(p)
                }
            }

            val issues = JSONArray()
            db.rawQuery("SELECT id,well_id,contractor,date,org_cost FROM inv_issues ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val s = JSONObject().put("n", c.getInt(0)).put("well_id", c.getInt(1))
                        .put("contractor", c.getString(2) ?: "").put("date", c.getString(3) ?: "")
                        .put("org_cost", c.getDouble(4))
                    val lines = JSONArray()
                    db.rawQuery("SELECT item_id,name_ar,name_en,unit,qty,source,cost FROM inv_issue_items WHERE issue_id=? ORDER BY item_id",
                        arrayOf(s.getInt("n").toString())).use { c2 ->
                        while (c2.moveToNext()) lines.put(
                            JSONObject().put("item_id", c2.getInt(0)).put("name_ar", c2.getString(1) ?: "")
                                .put("name_en", c2.getString(2) ?: "").put("unit", c2.getString(3) ?: "")
                                .put("qty", c2.getDouble(4)).put("source", c2.getString(5) ?: "")
                                .put("cost", c2.getDouble(6))
                        )
                    }
                    s.put("items", lines)
                    issues.put(s)
                }
            }

            // قائمة الانتظار: بنقرا كل عمود باسمه (مش بترتيب ثابت) عشان أي عمود
            // يتضاف أو ترتيبه يتغيّر ما يزحلقش القيم على بعضها.
            val wait = JSONArray()
            val wlCols = listOf("village", "area", "visit_date", "visited_by", "guide_name",
                                "imam", "imam_phone", "guide_phone", "priority", "notes",
                                "well_id", "converted_at")
            db.rawQuery("SELECT id," + wlCols.joinToString(",") + " FROM waitlist ORDER BY id", null).use { c ->
                val idx = HashMap<String, Int>()
                for (k in wlCols) idx[k] = c.getColumnIndex(k)
                while (c.moveToNext()) {
                    val o = JSONObject().put("n", c.getInt(0))
                    for (k in wlCols) {
                        val i = idx[k] ?: -1
                        if (i < 0) continue
                        when {
                            c.isNull(i) -> o.put(k, JSONObject.NULL)
                            k == "priority" || k == "well_id" -> o.put(k, c.getInt(i))
                            else -> o.put(k, if (c.getString(i) == null) "" else str(JSONObject().put(k, c.getString(i)), k))
                        }
                    }
                    wait.put(o)
                }
            }

            // أوقات الخانات لكل صف (مقارنة خانة بخانة مع السيرفر)
            val ftTables = mapOf("wells" to "wells", "inventory" to "inv_items",
                                 "purchases" to "inv_purchases", "issues" to "inv_issues",
                                 "waitlist" to "waitlist")
            for ((coll, tbl) in ftTables) {
                val arr = out.optJSONArray(coll) ?: continue
                val ft = HashMap<Int, String>()
                try {
                    db.rawQuery("SELECT id,ifnull(ftimes,'{}') FROM $tbl", null).use { c ->
                        while (c.moveToNext()) ft[c.getInt(0)] = c.getString(1) ?: "{}"
                    }
                } catch (e: Exception) { /* العمود لسه مش موجود */ }
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    val v = ft[o.optInt("n", 0)] ?: "{}"
                    o.put("ftimes", if (v.isBlank()) "{}" else v)
                }
            }

            out.put("wells", wells).put("inventory", items).put("purchases", purch)
                .put("issues", issues).put("waitlist", wait)

            // شواهد الحذف: الصفوف اللي اتمسحت على التليفون ولسه ماانتشرتش
            for ((coll, n, at) in WellsDb.pendingDeletes(db)) {
                val arr = out.optJSONArray(coll) ?: JSONArray()
                arr.put(JSONObject().put("n", n).put("deleted", true).put("deleted_at", at))
                out.put(coll, arr)
            }
        }
        return out.toString()
    }

    // ======================= تطبيق صفوف السيرفر =======================

    private val FILL_TABLES = linkedMapOf(
        "wells" to "wells", "waitlist" to "waitlist", "inventory" to "inv_items",
        "purchases" to "inv_purchases", "issues" to "inv_issues"
    )

    /** تعبئة الخانات الفاضية بس من الكمبيوتر: مش بيستبدل ولا يمسح أي قيمة موجودة. */
    fun fill(ctx: Context, json: String): String {
        val d = JSONObject(json)
        var filled = 0
        open(ctx).use { db ->
            db.beginTransaction()
            try {
                for ((coll, table) in FILL_TABLES) {
                    val arr = d.optJSONArray(coll) ?: continue
                    val cols = ArrayList<String>()
                    db.rawQuery("PRAGMA table_info($table)", null).use { c ->
                        while (c.moveToNext()) cols.add(c.getString(1))
                    }
                    for (i in 0 until arr.length()) {
                        val row = arr.optJSONObject(i) ?: continue
                        val n = row.optLong("n", 0)
                        if (n <= 0) continue
                        val keys = row.keys()
                        while (keys.hasNext()) {
                            val k = keys.next()
                            if (k == "n" || !cols.contains(k)) continue
                            val v = row.get(k)
                            if (v == null || v == JSONObject.NULL) continue
                            val text = v.toString().trim()
                            if (text.isEmpty() || text.equals("null", true)) continue
                            val cur = db.rawQuery("select $k from $table where id=?", arrayOf(n.toString()))
                                .use { c -> if (c.moveToNext()) c.getString(0) else null }
                            if (cur != null && cur.trim().isNotEmpty() && !cur.trim().equals("null", true)) continue
                            db.execSQL("update $table set $k=? where id=?", arrayOf<Any?>(text, n))
                            filled++
                        }
                    }
                }
                db.setTransactionSuccessful()
            } catch (e: Exception) {
                throw IllegalStateException("تعذّرت التعبئة: " + (e.message ?: ""))
            } finally {
                db.endTransaction()
            }
        }
        return JSONObject().put("ok", true).put("filled", filled).toString()
    }

    /** كتابة صفوف في سجل المزامنة المحلي. */
    fun logAdd(ctx: Context, json: String): String {
        val arr = JSONArray(json)
        var n = 0
        open(ctx).use { db ->
            db.beginTransaction()
            try {
                db.execSQL(
                    "CREATE TABLE IF NOT EXISTS sync_log (id INTEGER PRIMARY KEY AUTOINCREMENT, " +
                        "ts TEXT NOT NULL, batch TEXT NOT NULL, device TEXT NOT NULL, coll TEXT, " +
                        "title TEXT, field TEXT, old_value TEXT, new_value TEXT, direction TEXT, " +
                        "status TEXT NOT NULL, reason TEXT)"
                )
                for (i in 0 until arr.length()) {
                    val o = arr.optJSONObject(i) ?: continue
                    db.execSQL(
                        "insert into sync_log (ts,batch,device,coll,title,field,old_value,new_value,direction,status,reason) " +
                            "values (?,?,?,?,?,?,?,?,?,?,?)",
                        arrayOf<Any?>(
                            o.optString("ts"), o.optString("batch"), o.optString("device", "app"),
                            o.optString("coll"), o.optString("title"), o.optString("field"),
                            o.optString("old"), o.optString("new"), o.optString("direction"),
                            o.optString("status", "ok"), o.optString("reason")
                        )
                    )
                    n++
                }
                db.setTransactionSuccessful()
            } catch (e: Exception) {
                throw IllegalStateException("تعذّر تسجيل السجل: " + (e.message ?: ""))
            } finally {
                db.endTransaction()
            }
        }
        return JSONObject().put("ok", true).put("rows", n).toString()
    }

    /** آخر دفعات السجل (الأحدث الأول) بشكل جاهز للنافذة. */
    fun logTail(ctx: Context, limit: Int = 300): String {
        val out = JSONArray()
        open(ctx).use { db ->
            db.execSQL(
                "CREATE TABLE IF NOT EXISTS sync_log (id INTEGER PRIMARY KEY AUTOINCREMENT, " +
                    "ts TEXT NOT NULL, batch TEXT NOT NULL, device TEXT NOT NULL, coll TEXT, " +
                    "title TEXT, field TEXT, old_value TEXT, new_value TEXT, direction TEXT, " +
                    "status TEXT NOT NULL, reason TEXT)"
            )
            val batches = LinkedHashMap<String, JSONObject>()
            db.rawQuery("select * from sync_log order by id desc limit ?", arrayOf(limit.toString())).use { c ->
                while (c.moveToNext()) {
                    val b = c.getString(2)
                    val batch = batches.getOrPut(b) {
                        JSONObject().put("batch", b).put("ts", c.getString(1)).put("rows", JSONArray())
                    }
                    val row = JSONObject()
                        .put("title", c.getString(5) ?: "")
                        .put("field", c.getString(6) ?: "")
                        .put("old", c.getString(7) ?: "")
                        .put("new", c.getString(8) ?: "")
                        .put("direction", c.getString(9) ?: "")
                        .put("status", c.getString(10) ?: "ok")
                        .put("reason", c.getString(11) ?: "")
                        .put("device", c.getString(3) ?: "app")
                    batch.getJSONArray("rows").put(row)
                }
            }
            for (b in batches.values) out.put(b)
        }
        return JSONObject().put("batches", out).toString()
    }

    /** بيطبّق صفوف جاية من السيرفر محلياً. بيرجّع عدد الصفوف اللي اتغيّرت. */
    fun apply(ctx: Context, json: String): String {
        val d = JSONObject(json)
        var changed = 0
        open(ctx).use { db ->
            db.beginTransaction()
            try {
                d.optJSONArray("wells")?.let { arr ->
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        val n = o.optInt("n", 0)
                        if (n <= 0) continue
                        if (o.optBoolean("deleted", false)) {
                            db.execSQL("DELETE FROM wells WHERE id=?", arrayOf<Any?>(n)); changed++
                        } else {
                            val args = (WELL_COLS.map { str(o, it).ifEmpty { null } } + n).toTypedArray()
                            db.execSQL("INSERT OR REPLACE INTO wells (${WELL_COLS.joinToString(",")},id) VALUES " +
                                "(${WELL_COLS.joinToString(",") { "?" }},?)", args)
                            changed++
                        }
                    }
                }
                d.optJSONArray("inventory")?.let { arr ->
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        val n = o.optInt("n", 0)
                        if (n <= 0) continue
                        if (o.optBoolean("deleted", false)) {
                            db.execSQL("DELETE FROM inv_items WHERE id=?", arrayOf<Any?>(n))
                        } else {
                            db.execSQL(
                                "INSERT OR REPLACE INTO inv_items (id,name_ar,name_en,unit,qty_per_well,price,stock) VALUES (?,?,?,?,?,?,?)",
                                arrayOf<Any?>(
                                    n, o.optString("name_ar", ""), o.optString("name_en", ""),
                                    o.optString("unit", ""), o.optDouble("qty_per_well", 0.0),
                                    o.optDouble("price", 0.0), o.optDouble("stock", 0.0)
                                )
                            )
                        }
                        changed++
                    }
                }
                d.optJSONArray("purchases")?.let { arr ->
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        val n = o.optInt("n", 0)
                        if (n <= 0) continue
                        db.execSQL("DELETE FROM inv_purchase_items WHERE purchase_id=?", arrayOf<Any?>(n))
                        if (o.optBoolean("deleted", false)) {
                            db.execSQL("DELETE FROM inv_purchases WHERE id=?", arrayOf<Any?>(n))
                        } else {
                            db.execSQL(
                                "INSERT OR REPLACE INTO inv_purchases (id,date,kind,wells_count,supplier,note,total_cost) VALUES (?,?,?,?,?,?,?)",
                                arrayOf<Any?>(
                                    n, o.optString("date", ""), o.optString("kind", ""),
                                    o.optInt("wells_count", 0), o.optString("supplier", ""),
                                    o.optString("note", ""), o.optDouble("total_cost", 0.0)
                                )
                            )
                            val lines = o.optJSONArray("items") ?: JSONArray()
                            for (j in 0 until lines.length()) {
                                val ln = lines.getJSONObject(j)
                                db.execSQL(
                                    "INSERT INTO inv_purchase_items (purchase_id,item_id,name_ar,unit,qty,cost) VALUES (?,?,?,?,?,?)",
                                    arrayOf<Any?>(
                                        n, ln.optInt("item_id", 0), ln.optString("name_ar", ""),
                                        ln.optString("unit", ""), ln.optDouble("qty", 0.0),
                                        ln.optDouble("cost", 0.0)
                                    )
                                )
                            }
                        }
                        changed++
                    }
                }
                d.optJSONArray("issues")?.let { arr ->
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        val n = o.optInt("n", 0)
                        if (n <= 0) continue
                        db.execSQL("DELETE FROM inv_issue_items WHERE issue_id=?", arrayOf<Any?>(n))
                        if (o.optBoolean("deleted", false)) {
                            db.execSQL("DELETE FROM inv_issues WHERE id=?", arrayOf<Any?>(n))
                        } else {
                            db.execSQL(
                                "INSERT OR REPLACE INTO inv_issues (id,well_id,contractor,date,org_cost) VALUES (?,?,?,?,?)",
                                arrayOf<Any?>(
                                    n, o.optInt("well_id", 0), o.optString("contractor", ""),
                                    o.optString("date", ""), o.optDouble("org_cost", 0.0)
                                )
                            )
                            val lines = o.optJSONArray("items") ?: JSONArray()
                            for (j in 0 until lines.length()) {
                                val ln = lines.getJSONObject(j)
                                db.execSQL(
                                    "INSERT INTO inv_issue_items (issue_id,item_id,name_ar,name_en,unit,qty,source,cost) VALUES (?,?,?,?,?,?,?,?)",
                                    arrayOf<Any?>(
                                        n, ln.optInt("item_id", 0), ln.optString("name_ar", ""),
                                        ln.optString("name_en", ""), ln.optString("unit", ""),
                                        ln.optDouble("qty", 0.0), ln.optString("source", ""),
                                        ln.optDouble("cost", 0.0)
                                    )
                                )
                            }
                        }
                        changed++
                    }
                }
                d.optJSONArray("waitlist")?.let { arr ->
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        val n = o.optInt("n", 0)
                        if (n <= 0) continue
                        if (o.optBoolean("deleted", false)) {
                            db.execSQL("DELETE FROM waitlist WHERE id=?", arrayOf<Any?>(n))
                        } else {
                            // بالاسم: أي عمود جاي من السيرفر بيتكتب في عموده الصح
                            val cols = ArrayList<String>()
                            db.rawQuery("PRAGMA table_info(waitlist)", null).use { c ->
                                while (c.moveToNext()) cols.add(c.getString(1))
                            }
                            val names = ArrayList<String>()
                            val vals = ArrayList<Any?>()
                            names.add("id"); vals.add(n)
                            val keys = o.keys()
                            while (keys.hasNext()) {
                                val k = keys.next()
                                if (k == "n" || k == "deleted" || k == "deleted_at" || k == "updated_at") continue
                                if (!cols.contains(k)) continue
                                names.add(k)
                                vals.add(if (o.isNull(k)) null else o.get(k))
                            }
                            db.execSQL(
                                "INSERT OR REPLACE INTO waitlist (" + names.joinToString(",") + ") VALUES (" +
                                    names.joinToString(",") { "?" } + ")",
                                vals.toTypedArray()
                            )
                        }
                        changed++
                    }
                }
                // أوقات الخانات تنزل مع الصف (INSERT OR REPLACE بيمسحها)
                for ((coll, table) in FILL_TABLES) {
                    val arr = d.optJSONArray(coll) ?: continue
                    for (i in 0 until arr.length()) {
                        val o = arr.getJSONObject(i)
                        val ft = o.optString("ftimes", "")
                        if (o.optBoolean("deleted", false) || ft.isEmpty()) continue
                        db.execSQL("UPDATE $table SET ftimes=? WHERE id=?", arrayOf<Any?>(ft, o.optInt("n", 0)))
                    }
                }
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
        return JSONObject().put("ok", true).put("changed", changed).toString()
    }

    /** بعد الدفع: السيرفر بيدي أرقام جديدة للصفوف الجديدة، وبنظبط أرقامها محلياً. */
    fun remap(ctx: Context, json: String): String {
        val d = JSONObject(json)
        val tables = mapOf(
            "wells" to "wells", "inventory" to "inv_items", "purchases" to "inv_purchases",
            "issues" to "inv_issues", "waitlist" to "waitlist"
        )
        var changed = 0
        open(ctx).use { db ->
            db.beginTransaction()
            try {
                for ((coll, table) in tables) {
                    val m = d.optJSONObject(coll) ?: continue
                    val moves = ArrayList<Pair<Int, Int>>()
                    for (oldKey in m.keys()) {
                        val o = oldKey.toIntOrNull() ?: continue
                        val x = m.optInt(oldKey, 0)
                        if (x > 0 && x != o) moves.add(o to x)
                    }
                    // على خطوتين (رقم مؤقت سالب) عشان رقم جديد ما يخبطش في صف لسه ما اتنقلش
                    for ((oldN, newN) in moves.map { it.first to -it.second } + moves.map { -it.second to it.second }) {
                        db.execSQL("UPDATE $table SET id=? WHERE id=?", arrayOf<Any?>(newN, oldN))
                        if (coll == "purchases") {
                            db.execSQL("UPDATE inv_purchase_items SET purchase_id=? WHERE purchase_id=?", arrayOf<Any?>(newN, oldN))
                        }
                        if (coll == "issues") {
                            db.execSQL("UPDATE inv_issue_items SET issue_id=? WHERE issue_id=?", arrayOf<Any?>(newN, oldN))
                        }
                        if (coll == "wells") {
                            db.execSQL("UPDATE inv_issues SET well_id=? WHERE well_id=?", arrayOf<Any?>(newN, oldN))
                            db.execSQL("UPDATE waitlist SET well_id=? WHERE well_id=?", arrayOf<Any?>(newN, oldN))
                        }
                        changed++
                    }
                }
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
        return JSONObject().put("ok", true).put("remapped", changed).toString()
    }
}
