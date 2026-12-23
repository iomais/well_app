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
import kotlin.math.floor
import kotlin.math.round

/**
 * قاعدة البيانات المحلية: wells + inv_* (المخزن) + waitlist (قائمة الانتظار).
 * النسخة بتتنسخ من assets أول تشغيل، وبعد كده كل حاجة بتتقرأ وتتكتب في filesDir.
 */
object WellsDb {

    const val DB_NAME = "wells.db"
    const val SRC_STORE = "من المخزن"
    const val SRC_VILLAGE = "مساهمة أهل القرية"
    const val UNDEFINED = "غير محدد"

    /** حقول الفورم الـ15 بنفس ترتيب الموقع (id مش منها). */
    private val COLS = listOf(
        "imam", "village", "area", "well_name", "well_no", "imam_phone",
        "location", "cycle", "start_date", "open_date", "depth", "last_visit",
        "deputy_phone", "mayor_phone", "notes"
    )
    private val SELECT_COLS = listOf("id") + COLS

    /** الأعمدة الرقمية: كلها أعداد صحيحة في القاعدة (170 مش 170.0). */
    private val INT_COLS = mapOf(
        "wells" to listOf("depth"),
        "waitlist" to listOf("priority"),
        "inv_items" to listOf("qty_per_well", "price", "stock"),
        "inv_purchases" to listOf("total_cost", "wells_count"),
        "inv_purchase_items" to listOf("qty", "cost"),
        "inv_issues" to listOf("org_cost"),
        "inv_issue_items" to listOf("qty", "cost")
    )
    private val NUM_COLS = setOf("depth")

    /** الرقم الصحيح يفضل صحيح (170 مش 170.0)، واللي فيه كسور يفضل زي ما هو (170.5). */
    internal fun numText(v: String?): String {
        val s = (v ?: "").trim()
        if (s.isEmpty() || s.equals("null", true)) return ""
        val d = s.toDoubleOrNull() ?: return s
        if (d.isNaN() || d.isInfinite() || kotlin.math.abs(d) >= 1e15) return s
        return if (d == floor(d)) d.toLong().toString() else s
    }

    private val WAIT_TEXT = listOf("village", "area", "visited_by", "guide_name", "guide_phone", "notes")


    /** نص من الجسر: الفاضي والنص "null" بيتحولوا لفاضي. */
    private fun text(v: String?): String {
        val t = (v ?: "").trim()
        return if (t.equals("null", true)) "" else t
    }

    /** مرة واحدة: بنحوّل أي نص "null" قديم في القاعدة لقيمة فاضية (NULL)، بعد نسخة أمان. */
    private fun cleanNullText(ctx: Context) {
        val f = localFile(ctx)
        if (!f.exists()) return
        val db = open(ctx)
        try {
            var found = 0
            val tables = mutableListOf<String>()
            db.rawQuery("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'", null).use { c ->
                while (c.moveToNext()) tables.add(c.getString(0))
            }
            val targets = mutableListOf<Pair<String, String>>()
            for (t in tables) {
                db.rawQuery("PRAGMA table_info($t)", null).use { c ->
                    while (c.moveToNext()) {
                        val name = c.getString(1)
                        val type = (c.getString(2) ?: "").uppercase()
                        if (type.contains("TEXT") || type.isEmpty()) targets.add(t to name)
                    }
                }
            }
            for ((t, col) in targets) {
                db.rawQuery("SELECT count(*) FROM $t WHERE lower(trim($col))='null'", null).use { c ->
                    if (c.moveToNext()) found += c.getInt(0)
                }
            }
            if (found == 0) return
            try {
                val bak = java.io.File(f.parentFile, f.name + ".bak-nullclean")
                if (!bak.exists()) f.copyTo(bak, overwrite = true)
            } catch (e: Exception) { /* لو النسخة فشلت منكملش التنضيف */ return }
            for ((t, col) in targets) {
                db.execSQL("UPDATE $t SET $col=NULL WHERE lower(trim($col))='null'")
            }
        } catch (e: Exception) {
            // مش هنوقف التطبيق لو التنضيف فشل
        } finally {
            db.close()
        }
    }


    /** مرة واحدة: أسماء الأعلام في الداتا القديمة تتحول كابيتال (العربي مش بيتأثر)، بعد نسخة أمان. */
    private fun upperNames(ctx: Context) {
        val f = localFile(ctx)
        if (!f.exists()) return
        val cols = mapOf(
            "wells" to listOf("imam", "village", "area"),
            "waitlist" to listOf("village", "area", "imam")
        )
        val db = open(ctx)
        try {
            val have = HashMap<String, List<String>>()
            for ((t, cs) in cols) {
                val list = ArrayList<String>()
                db.rawQuery("PRAGMA table_info($t)", null).use { cu ->
                    while (cu.moveToNext()) list.add(cu.getString(1))
                }
                have[t] = cs.filter { list.contains(it) }
            }
            var found = 0
            for ((t, cs) in have) for (c in cs) {
                db.rawQuery("SELECT count(*) FROM $t WHERE $c IS NOT NULL AND $c <> upper($c)", null).use { cu ->
                    if (cu.moveToNext()) found += cu.getInt(0)
                }
            }
            if (found == 0) return
            try {
                val bak = java.io.File(f.parentFile, f.name + ".bak-uppernames")
                if (!bak.exists()) f.copyTo(bak, overwrite = true)
            } catch (e: Exception) { return }
            for ((t, cs) in have) for (c in cs) {
                db.execSQL("UPDATE $t SET $c = upper($c) WHERE $c IS NOT NULL AND $c <> upper($c)")
            }
        } catch (e: Exception) {
            // مش هنوقف التطبيق
        } finally {
            db.close()
        }
    }


    /** يقرأ الموقع عشري أو درجة/دقيقة/ثانية. */
    private fun parseLoc(v: String?): Pair<Double, Double>? {
        val t = (v ?: "").trim()
        if (t.isEmpty() || t.equals("null", true)) return null
        Regex("^(-?\\d+(?:\\.\\d+)?)\\s*[, ]\\s*(-?\\d+(?:\\.\\d+)?)$").find(t)?.let { m ->
            val la = m.groupValues[1].toDoubleOrNull() ?: return null
            val lo = m.groupValues[2].toDoubleOrNull() ?: return null
            return if (Math.abs(la) <= 90 && Math.abs(lo) <= 180) Pair(la, lo) else null
        }
        val re = Regex("(-?\\d+(?:\\.\\d+)?)\\s*(?:°|deg|d)?\\s*(?:(\\d+(?:\\.\\d+)?)\\s*(?:'|′|m)?\\s*)?(?:(\\d+(?:\\.\\d+)?)\\s*(?:\"|″|s)?\\s*)?([NSEW])",
            RegexOption.IGNORE_CASE)
        val ms = re.findAll(t).toList()
        if (ms.size < 2) return null
        fun one(m: MatchResult): Double {
            val d = Math.abs(m.groupValues[1].toDoubleOrNull() ?: return 0.0)
            val mi = m.groupValues[2].toDoubleOrNull() ?: 0.0
            val se = m.groupValues[3].toDoubleOrNull() ?: 0.0
            var x = d + mi / 60.0 + se / 3600.0
            val h = m.groupValues[4].uppercase()
            if (h == "S" || h == "W" || m.groupValues[1].startsWith("-")) x = -x
            return x
        }
        val a = one(ms[0]); val b = one(ms[1])
        val first = ms[0].groupValues[4].uppercase()
        val la = if (first == "N" || first == "S") a else b
        val lo = if (first == "N" || first == "S") b else a
        if (Math.abs(la) > 90 || Math.abs(lo) > 180) return null
        return Pair(la, lo)
    }

    /** مرة واحدة: أي إحداثيات متخزنة بدقايق وثواني تتحول لعشري، مع نسخة أمان وتقرير
     *  بالقيم اللي مش مفهومة (بتتساب زي ما هي). */
    private fun normalizeLocations(ctx: Context) {
        val f = localFile(ctx)
        if (!f.exists()) return
        val db = open(ctx)
        try {
            val todo = ArrayList<Pair<String, Long>>()
            val unknown = ArrayList<String>()
            db.rawQuery("SELECT id, well_no, well_name, location FROM wells", null).use { c ->
                while (c.moveToNext()) {
                    val loc = c.getString(3) ?: continue
                    if (loc.trim().isEmpty() || loc.trim().equals("null", true)) continue
                    val p = parseLoc(loc)
                    if (p == null) {
                        unknown.add("بئر " + (c.getString(1) ?: c.getLong(0).toString()) + " — " + (c.getString(2) ?: "") + ": " + loc)
                        continue
                    }
                    val la = Math.round(p.first * 1e6) / 1e6
                    val lo = Math.round(p.second * 1e6) / 1e6
                    val newV = la.toString() + ", " + lo.toString()
                    if (newV != loc.trim()) todo.add(Pair(newV, c.getLong(0)))
                }
            }
            if (todo.isEmpty() && unknown.isEmpty()) return
            try {
                val bak = java.io.File(f.parentFile, f.name + ".bak-locations")
                if (!bak.exists()) f.copyTo(bak, overwrite = true)
            } catch (e: Exception) { return }
            for ((newV, id) in todo) db.execSQL("UPDATE wells SET location=? WHERE id=?", arrayOf<Any>(newV, id))
            if (unknown.isNotEmpty()) {
                try {
                    java.io.File(ctx.filesDir, "location-report.txt").writeText(unknown.joinToString("\n"), Charsets.UTF_8)
                } catch (e: Exception) { /* مش مشكلة */ }
            }
        } catch (e: Exception) {
            // مش هنوقف التطبيق
        } finally {
            db.close()
        }
    }

    fun localFile(ctx: Context): File = File(ctx.filesDir, DB_NAME)

    /** ينسخ النسخة اللي في assets أول مرة بس، ويرجّع ملف القاعدة المحلي. */
    fun ensure(ctx: Context): File {
        val out = localFile(ctx)
        if (!out.exists() || out.length() == 0L) {
            ctx.assets.open(DB_NAME).use { input ->
                out.outputStream().use { output -> input.copyTo(output) }
            }
        }
        migrate(out)
        return out
    }

    /** ترقية بسيطة: نضيف الأعمدة الجديدة للنسخ اللي اتعملت قبل كده. */
    private fun migrate(f: File) {
        try {
            SQLiteDatabase.openDatabase(f.path, null, SQLiteDatabase.OPEN_READWRITE).use { d ->
                val cols = HashSet<String>()
                d.rawQuery("PRAGMA table_info(waitlist)", null).use { c ->
                    while (c.moveToNext()) cols.add(c.getString(1))
                }
                // عمود «عاطل» (تبديل مفتوح/عاطل) للنسخ القديمة
                val wcols = HashSet<String>()
                d.rawQuery("PRAGMA table_info(wells)", null).use { c ->
                    while (c.moveToNext()) wcols.add(c.getString(1))
                }
                if (!wcols.contains("broken")) {
                    d.execSQL("ALTER TABLE wells ADD COLUMN broken INTEGER NOT NULL DEFAULT 0")
                }
                if (!cols.contains("guide_name")) {
                    d.execSQL("ALTER TABLE waitlist ADD COLUMN guide_name TEXT")
                }
                // أوقات الخانات: بنبذر الصفوف القديمة بوقت ثابت (نفس بذرة السيرفر)
                for (t in listOf("wells", "waitlist", "inv_items", "inv_purchases", "inv_issues")) {
                    val tcols = ArrayList<String>()
                    d.rawQuery("PRAGMA table_info($t)", null).use { c ->
                        while (c.moveToNext()) tcols.add(c.getString(1))
                    }
                    if (tcols.isEmpty() || tcols.contains("ftimes")) continue
                    d.execSQL("ALTER TABLE $t ADD COLUMN ftimes TEXT")
                    val keys = when (t) {
                        "wells" -> COLS
                        "waitlist" -> listOf("village", "area", "visit_date", "visited_by", "guide_name",
                                             "imam", "imam_phone", "guide_phone", "priority", "notes")
                        "inv_items" -> listOf("name_ar", "name_en", "unit", "qty_per_well", "price", "stock")
                        "inv_purchases" -> listOf("date", "kind", "wells_count", "supplier", "note", "total_cost")
                        else -> listOf("well_id", "contractor", "date", "org_cost")
                    }
                    val seed = JSONObject()
                    for (k in keys) if (tcols.contains(k)) seed.put(k, "2026-01-01T00:00:00")
                    d.execSQL("UPDATE $t SET ftimes=?", arrayOf<Any?>(seed.toString()))
                }
                // شواهد الحذف: الصفوف اللي اتمسحت هنا ولسه محتاجة تنتشر للمزامنة
                d.execSQL(
                    "CREATE TABLE IF NOT EXISTS sync_deleted (" +
                        "coll TEXT NOT NULL, n INTEGER NOT NULL, deleted_at TEXT NOT NULL, " +
                        "PRIMARY KEY (coll, n))"
                )
                // سجل المزامنة (نفس شكل السجل على الموقع)
                d.execSQL(
                    "CREATE TABLE IF NOT EXISTS sync_log (" +
                        "id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, batch TEXT NOT NULL, " +
                        "device TEXT NOT NULL, coll TEXT, title TEXT, field TEXT, old_value TEXT, " +
                        "new_value TEXT, direction TEXT, status TEXT NOT NULL, reason TEXT)"
                )
                // الأرقام: الأعمدة الرقمية تبقى INTEGER في القاعدة نفسها (آمنة لو اتنفذت كل مرة)
                intColumns(d)
            }
        } catch (e: Exception) {
            // لو الترقية فشلت منسيبش التطبيق يقف؛ الشاشة هتشتغل بالقديم
        }
    }

    /**
     * مرة واحدة (وقابلة للتكرار): أي عمود رقمي لسه مش INTEGER بيتعاد بناء الجدول بـINTEGER،
     * عشان 170 تتخزن وتتقري 170 مش 170.0. أي كسر حقيقي بيفضل زي ما هو — مفيش تقريب.
     */
    private fun intColumns(d: SQLiteDatabase) {
        for ((t, cols) in INT_COLS) {
            val names = ArrayList<String>()
            val types = HashMap<String, String>()
            d.rawQuery("PRAGMA table_info($t)", null).use { c ->
                while (c.moveToNext()) {
                    val n = c.getString(1)
                    names.add(n)
                    types[n] = (c.getString(2) ?: "").uppercase()
                }
            }
            if (names.isEmpty()) continue
            val need = cols.filter { types.containsKey(it) && !(types[it] ?: "").contains("INT") }
            if (need.isEmpty()) continue
            val ddl = d.rawQuery("SELECT sql FROM sqlite_master WHERE type='table' AND name=?", arrayOf(t)).use { c ->
                if (c.moveToNext()) c.getString(0) else null
            } ?: continue
            var newDdl = ddl
            for (c0 in need) {
                newDdl = Regex("(?i)(\\b" + Regex.escape(c0) + "\\b\\s+)(REAL|FLOAT|DOUBLE|NUMERIC|DECIMAL|TEXT)")
                    .replaceFirst(newDdl, "\$1INTEGER")
            }
            val tmp = t + "__int"
            newDdl = Regex("(?i)CREATE\\s+TABLE\\s+(IF\\s+NOT\\s+EXISTS\\s+)?[\"`\\[]?" + Regex.escape(t) + "[\"`\\]]?")
                .replaceFirst(newDdl, "CREATE TABLE $tmp")
            val collist = names.joinToString(", ") { "\"$it\"" }
            val expr = names.joinToString(", ") { n ->
                if (need.contains(n))
                    "CASE WHEN \"$n\" = CAST(\"$n\" AS INTEGER) THEN CAST(\"$n\" AS INTEGER) ELSE \"$n\" END"
                else "\"$n\""
            }
            try {
                d.beginTransaction()
                d.execSQL("DROP TABLE IF EXISTS $tmp")
                d.execSQL(newDdl)
                d.execSQL("INSERT INTO $tmp ($collist) SELECT $expr FROM $t")
                d.execSQL("DROP TABLE $t")
                d.execSQL("ALTER TABLE $tmp RENAME TO $t")
                d.setTransactionSuccessful()
            } catch (e: Exception) {
                // فشل التحويل: الجدول القديم زي ما هو
            } finally {
                d.endTransaction()
            }
        }
    }

    private fun open(ctx: Context): SQLiteDatabase =
        SQLiteDatabase.openDatabase(ensure(ctx).path, null, SQLiteDatabase.OPEN_READWRITE)

    private fun err(msg: String): String = JSONObject().put("error", msg).toString()
    private fun ok(vararg pairs: Pair<String, Any>): String {
        val o = JSONObject().put("ok", true)
        for ((k, v) in pairs) o.put(k, v)
        return o.toString()
    }

    private fun now(): String = SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(Date())

    /** وقت ISO للشواهد (لازم يقارن صح مع وقت السيرفر). */
    internal fun isoNow(): String =
        SimpleDateFormat("yyyy-MM-dd'T'HH:mm:ss", Locale.US).apply {
            timeZone = java.util.TimeZone.getTimeZone("UTC")
        }.format(Date())

    /** حذف من ناحية التطبيق: الصف بيتشال من الجدول، وبنسجل شاهد حذف ينتشر مع المزامنة. */
    fun deleteRow(ctx: Context, json: String): String {
        val o = JSONObject(json)
        val coll = o.optString("coll", "")
        val n = o.optInt("n", 0)
        val table = mapOf(
            "wells" to "wells", "waitlist" to "waitlist", "inventory" to "inv_items",
            "purchases" to "inv_purchases", "issues" to "inv_issues"
        )[coll] ?: return err("نوع غير معروف")
        if (n <= 0) return err("رقم غير صحيح")
        open(ctx).use { db ->
            db.beginTransaction()
            try {
                db.execSQL(
                    "INSERT OR REPLACE INTO sync_deleted (coll,n,deleted_at) VALUES (?,?,?)",
                    arrayOf<Any?>(coll, n, isoNow())
                )
                db.execSQL("DELETE FROM $table WHERE id=?", arrayOf<Any?>(n))
                db.setTransactionSuccessful()
            } catch (e: Exception) {
                throw IllegalStateException("تعذّر الحذف: " + (e.message ?: ""))
            } finally {
                db.endTransaction()
            }
        }
        return ok("deleted" to n)
    }

    /** بعد نجاح الرفع: نشيل شواهد الحذف اللي اتبعتت. */
    fun deletedDone(ctx: Context, json: String): String {
        val d = JSONObject(json)
        var n = 0
        open(ctx).use { db ->
            for (coll in d.keys()) {
                val arr = d.optJSONArray(coll) ?: continue
                for (i in 0 until arr.length()) {
                    db.execSQL("DELETE FROM sync_deleted WHERE coll=? AND n=?",
                        arrayOf<Any?>(coll, arr.optInt(i, 0)))
                    n++
                }
            }
        }
        return ok("cleared" to n)
    }

    /** كل شواهد الحذف المعلّقة (بتروح مع snapshot). */
    internal fun pendingDeletes(db: SQLiteDatabase): List<Triple<String, Int, String>> {
        val out = ArrayList<Triple<String, Int, String>>()
        try {
            db.rawQuery("SELECT coll,n,deleted_at FROM sync_deleted", null).use { c ->
                while (c.moveToNext()) out.add(Triple(c.getString(0), c.getInt(1), c.getString(2)))
            }
        } catch (e: Exception) { /* الجدول لسه مش موجود */ }
        return out
    }

    /** رقم صالح غير سالب أو null (بيقبل الأرقام العربية والفواصل). */
    private fun num(v: Any?): Double? {
        if (v == null || v == JSONObject.NULL) return null
        var s = v.toString().trim()
        if (s.isEmpty()) return null
        s = s.map { ch ->
            when (ch) {
                in '\u0660'..'\u0669' -> ('0' + (ch - '\u0660'))
                in '\u06F0'..'\u06F9' -> ('0' + (ch - '\u06F0'))
                else -> ch
            }
        }.joinToString("")
        for (ch in listOf("\u200f", "\u200e", " ", "\u00a0", "\u066c", ",")) s = s.replace(ch, "")
        s = s.replace("\u066b", ".").replace("\u060c", ".")
        if (!Regex("^(\\d+(\\.\\d*)?|\\.\\d+)$").matches(s)) return null
        val d = s.toDoubleOrNull() ?: return null
        if (d.isNaN() || d.isInfinite() || d < 0) return null
        return d
    }

    private fun store(v: Double): Double = round(v * 1e6) / 1e6

    private fun possible(qtyPerWell: Double, stock: Double): Int =
        if (qtyPerWell <= 0) 0 else floor(stock / qtyPerWell + 1e-9).toInt()

    // ======================= الآبار =======================

    /** كتابة خانات جاية من السيرفر لأن وقتها أحدث (بتستبدل القيمة الموجودة). */
    fun setFields(ctx: Context, json: String): String {
        val d = JSONObject(json)
        var n = 0
        open(ctx).use { db ->
            val tables = mapOf("wells" to "wells", "waitlist" to "waitlist",
                               "inventory" to "inv_items", "purchases" to "inv_purchases",
                               "issues" to "inv_issues")
            db.beginTransaction()
            try {
                for ((coll, table) in tables) {
                    val arr = d.optJSONArray(coll) ?: continue
                    val cols = ArrayList<String>()
                    db.rawQuery("PRAGMA table_info($table)", null).use { c ->
                        while (c.moveToNext()) cols.add(c.getString(1))
                    }
                    for (i in 0 until arr.length()) {
                        val row = arr.optJSONObject(i) ?: continue
                        val id = row.optLong("n", 0)
                        if (id <= 0) continue
                        val names = ArrayList<String>()
                        val vals = ArrayList<Any?>()
                        val keys = row.keys()
                        while (keys.hasNext()) {
                            val k = keys.next()
                            if (k == "n" || k == "ftimes" || k == "deleted" || k == "deleted_at") continue
                            if (!cols.contains(k)) continue
                            names.add(k)
                            vals.add(if (row.isNull(k)) null else row.get(k))
                        }
                        if (names.isEmpty()) continue
                        vals.add(id)
                        db.execSQL("UPDATE $table SET " + names.joinToString(",") { "$it=?" } + " WHERE id=?",
                            vals.toTypedArray())
                        n++
                    }
                }
                db.setTransactionSuccessful()
            } finally {
                db.endTransaction()
            }
        }
        return JSONObject().put("ok", true).put("rows", n).toString()
    }

    fun wellsJson(ctx: Context): String {
        val arr = JSONArray()
        open(ctx).use { db ->
            db.rawQuery("SELECT ${SELECT_COLS.joinToString(",")} FROM wells ORDER BY id", null).use { c ->
                while (c.moveToNext()) arr.put(rowJson(c))
            }
        }
        return arr.toString()
    }

    /** إضافة أو تعديل بئر: لو فيه id موجود بيتعدّل، غير كده بيتضاف. بيرجّع الصف بعد الحفظ. */
    fun save(ctx: Context, json: String): String {
        val input = JSONObject(json)
        // JSONObject.optString بترجّع النص "null" للقيمة الفاضية، فبنتعامل معاها كفاضي
        val vals = COLS.map { c -> if (input.isNull(c)) "" else text(input.optString(c, "")) }
        val wanted = input.optString("id", "").trim().toIntOrNull()?.takeIf { it > 0 }
        open(ctx).use { db ->
            // أوقات الخانات: بنقارن بالقديم، وكل خانة اتغيّرت بتاخد وقت التعديل
            val oldVals = HashMap<String, String>()
            var oldFt = "{}"
            if (wanted != null && exists(db, wanted)) {
                db.rawQuery("SELECT ${COLS.joinToString(",")},ifnull(ftimes,'{}') FROM wells WHERE id=?",
                    arrayOf(wanted.toString())).use { c ->
                    if (c.moveToNext()) {
                        COLS.forEachIndexed { i, k -> oldVals[k] = if (c.isNull(i)) "" else text(c.getString(i)) }
                        oldFt = c.getString(COLS.size) ?: "{}"
                    }
                }
            }
            val id: Long = if (wanted != null && exists(db, wanted)) {
                val args = (vals.map { if (it.isEmpty()) null else it as Any? } + wanted).toTypedArray()
                db.execSQL("UPDATE wells SET ${COLS.joinToString(",") { "$it=?" }} WHERE id=?", args)
                wanted.toLong()
            } else {
                val cv = android.content.ContentValues()
                COLS.forEachIndexed { i, c -> if (vals[i].isEmpty()) cv.putNull(c) else cv.put(c, vals[i]) }
                db.insert("wells", null, cv)
            }
            val ft = try { JSONObject(oldFt) } catch (e: Exception) { JSONObject() }
            var touched = false
            val nowTs = isoNow()
            COLS.forEachIndexed { i, k ->
                val oldV = oldVals[k] ?: ""
                // الأرقام بتتقارن كأرقام: 170 و170.0 نفس الحاجة، مش تعديل
                val same = if (k in NUM_COLS) numText(oldV) == numText(vals[i]) else oldV == vals[i]
                if (!same) { ft.put(k, nowTs); touched = true }
            }
            if (touched) {
                db.execSQL("UPDATE wells SET ftimes=? WHERE id=?", arrayOf<Any?>(ft.toString(), id))
            }
            db.rawQuery("SELECT ${SELECT_COLS.joinToString(",")} FROM wells WHERE id=?", arrayOf(id.toString())).use { c ->
                if (c.moveToNext()) return rowJson(c).toString()
            }
        }
        return "{}"
    }

    /** يسجّل وقت تعديل خانات اتغيّرت على التليفون. */
    private fun touch(db: SQLiteDatabase, table: String, id: Int, vararg fields: String) {
        val old = db.rawQuery("SELECT ifnull(ftimes,'{}') FROM $table WHERE id=?", arrayOf(id.toString()))
            .use { c -> if (c.moveToNext()) c.getString(0) else null } ?: return
        val ft = try { JSONObject(old) } catch (e: Exception) { JSONObject() }
        val ts = isoNow()
        for (f in fields) ft.put(f, ts)
        db.execSQL("UPDATE $table SET ftimes=? WHERE id=?", arrayOf<Any?>(ft.toString(), id))
    }

    private fun exists(db: SQLiteDatabase, id: Int): Boolean =
        db.rawQuery("SELECT 1 FROM wells WHERE id=?", arrayOf(id.toString())).use { it.moveToNext() }

    private fun rowJson(c: Cursor): JSONObject {
        val row = JSONObject()
        for (i in SELECT_COLS.indices) {
            if (c.isNull(i)) {
                row.put(SELECT_COLS[i], JSONObject.NULL)
            } else {
                val raw = c.getString(i)
                row.put(SELECT_COLS[i], if (SELECT_COLS[i] in NUM_COLS) numText(raw) else raw)
            }
        }
        return row
    }

    // ======================= المخزن =======================

    private data class Item(
        val id: Int, val nameAr: String, val nameEn: String, val unit: String,
        val qtyPerWell: Double, val price: Double, val stock: Double
    )

    private fun items(db: SQLiteDatabase): List<Item> {
        val list = mutableListOf<Item>()
        db.rawQuery("SELECT id,name_ar,name_en,unit,qty_per_well,price,stock FROM inv_items ORDER BY id", null).use { c ->
            while (c.moveToNext()) list += Item(
                c.getInt(0), c.getString(1) ?: "", c.getString(2) ?: "", c.getString(3) ?: "",
                c.getDouble(4), c.getDouble(5), c.getDouble(6)
            )
        }
        return list
    }

    /** كل حالة المخزن مرة واحدة: الأصناف + المشتريات + الآبار + سجلات الصرف. */
    fun invJson(ctx: Context): String {
        val itemsArr = JSONArray()
        var enoughAll = -1
        open(ctx).use { db ->
            for (it in items(db)) {
                val e = possible(it.qtyPerWell, it.stock)
                itemsArr.put(
                    JSONObject()
                        .put("id", it.id).put("name_ar", it.nameAr).put("name_en", it.nameEn)
                        .put("unit", it.unit).put("qty_per_well", store(it.qtyPerWell))
                        .put("price", store(it.price)).put("stock", store(it.stock)).put("enough", e)
                )
                if (enoughAll < 0 || e < enoughAll) enoughAll = e
            }

            val purchases = JSONArray()
            db.rawQuery("SELECT id,date,kind,wells_count,supplier,note,total_cost FROM inv_purchases ORDER BY id DESC", null).use { c ->
                while (c.moveToNext()) {
                    val p = JSONObject()
                        .put("id", c.getInt(0)).put("date", c.getString(1) ?: "")
                        .put("kind", c.getString(2) ?: "").put("wells_count", c.getInt(3))
                        .put("supplier", c.getString(4) ?: "").put("note", c.getString(5) ?: "")
                        .put("total_cost", c.getDouble(6))
                    val lines = JSONArray()
                    db.rawQuery(
                        "SELECT item_id,name_ar,unit,qty,cost FROM inv_purchase_items WHERE purchase_id=? ORDER BY id",
                        arrayOf(p.getInt("id").toString())
                    ).use { c2 ->
                        while (c2.moveToNext()) lines.put(
                            JSONObject().put("item_id", c2.getInt(0)).put("name_ar", c2.getString(1) ?: "")
                                .put("unit", c2.getString(2) ?: "").put("qty", c2.getDouble(3)).put("cost", c2.getDouble(4))
                        )
                    }
                    p.put("items", lines)
                    purchases.put(p)
                }
            }

            val wells = JSONArray()
            db.rawQuery("SELECT id,well_no,well_name,village,area,imam FROM wells ORDER BY id", null).use { c ->
                while (c.moveToNext()) wells.put(
                    JSONObject().put("id", c.getInt(0)).put("well_no", c.getString(1) ?: "")
                        .put("well_name", c.getString(2) ?: "").put("village", c.getString(3) ?: "")
                        .put("area", c.getString(4) ?: "").put("imam", c.getString(5) ?: "")
                )
            }

            val issues = JSONArray()
            db.rawQuery("SELECT id,well_id,contractor,date,org_cost FROM inv_issues ORDER BY id", null).use { c ->
                while (c.moveToNext()) {
                    val isu = JSONObject()
                        .put("id", c.getInt(0)).put("well_id", c.getInt(1))
                        .put("contractor", c.getString(2) ?: "").put("date", c.getString(3) ?: "")
                        .put("org_cost", c.getDouble(4))
                    val lines = JSONArray()
                    db.rawQuery(
                        "SELECT item_id,name_ar,name_en,unit,qty,source,cost FROM inv_issue_items WHERE issue_id=? ORDER BY item_id",
                        arrayOf(isu.getInt("id").toString())
                    ).use { c2 ->
                        while (c2.moveToNext()) lines.put(
                            JSONObject().put("item_id", c2.getInt(0)).put("name_ar", c2.getString(1) ?: "")
                                .put("name_en", c2.getString(2) ?: "").put("unit", c2.getString(3) ?: "")
                                .put("qty", c2.getDouble(4)).put("source", c2.getString(5) ?: "")
                                .put("cost", c2.getDouble(6))
                        )
                    }
                    isu.put("items", lines)
                    issues.put(isu)
                }
            }

            return JSONObject()
                .put("items", itemsArr)
                .put("enough_all", if (enoughAll < 0) 0 else enoughAll)
                .put("purchases", purchases)
                .put("wells", wells)
                .put("issues", issues)
                .toString()
        }
    }

    fun invPrice(ctx: Context, json: String): String {
        val d = JSONObject(json)
        val price = num(d.opt("price")) ?: return err("أدخل رقماً صحيحاً للسعر.")
        val id = d.optInt("id", 0)
        open(ctx).use { db ->
            db.execSQL("UPDATE inv_items SET price=? WHERE id=?", arrayOf<Any?>(store(price), id))
            db.rawQuery("SELECT 1 FROM inv_items WHERE id=?", arrayOf(id.toString())).use { c ->
                if (!c.moveToNext()) return err("الصنف غير موجود.")
            }
            touch(db, "inv_items", id, "price")
        }
        return ok()
    }

    /** شراء: أطقم كاملة بعدد آبار، أو أصناف ناقصة بكميات مخصصة. */
    fun invPurchase(ctx: Context, json: String): String {
        val d = JSONObject(json)
        val partial = d.optString("mode") == "partial"
        val supplier = d.optString("supplier").trim().ifEmpty { UNDEFINED }
        val note = d.optString("note").trim()
        val db = open(ctx)
        try {
            db.beginTransaction()
            val list = items(db)
            val bought = mutableListOf<Triple<Item, Double, Double>>()
            var total = 0.0
            var count = 0
            if (partial) {
                val q = d.optJSONObject("items") ?: JSONObject()
                for (it in list) {
                    val raw = q.opt(it.id.toString())
                    if (raw == null || raw == JSONObject.NULL || raw.toString().trim().isEmpty()) continue
                    val qty = num(raw) ?: run {
                        db.endTransaction()
                        return err("الكمية غير صحيحة للصنف: " + it.nameAr)
                    }
                    if (qty <= 0) continue
                    val cost = store(qty * it.price)
                    bought += Triple(it, store(qty), cost)
                    total += cost
                }
                if (bought.isEmpty()) {
                    db.endTransaction()
                    return err("أدخل كمية لصنف واحد على الأقل.")
                }
            } else {
                val cnt = num(d.opt("count"))
                if (cnt == null || cnt < 1 || cnt != floor(cnt)) {
                    db.endTransaction()
                    return err("أدخل عدداً صحيحاً للآبار (1 أو أكثر).")
                }
                count = cnt.toInt()
                for (it in list) {
                    val added = store(it.qtyPerWell * count)
                    val cost = store(added * it.price)
                    bought += Triple(it, added, cost)
                    total += added * it.price
                }
            }
            db.execSQL(
                "INSERT INTO inv_purchases (date,kind,wells_count,supplier,note,total_cost) VALUES (?,?,?,?,?,?)",
                arrayOf<Any?>(now(), if (partial) "partial" else "full", count, supplier, note, store(total))
            )
            val pid = db.rawQuery("SELECT last_insert_rowid()", null).use { c -> c.moveToNext(); c.getInt(0) }
            for ((it, qty, cost) in bought) {
                db.execSQL("UPDATE inv_items SET stock=? WHERE id=?", arrayOf<Any?>(store(it.stock + qty), it.id))
                touch(db, "inv_items", it.id, "stock")
                if (partial) {
                    db.execSQL(
                        "INSERT INTO inv_purchase_items (purchase_id,item_id,name_ar,unit,qty,cost) VALUES (?,?,?,?,?,?)",
                        arrayOf<Any?>(pid, it.id, it.nameAr, it.unit, store(qty), cost)
                    )
                }
            }
            db.setTransactionSuccessful()
            db.endTransaction()
            return ok("id" to pid)
        } catch (e: Exception) {
            try { db.endTransaction() } catch (_: Exception) {}
            return err("تعذّر الحفظ: " + (e.message ?: ""))
        } finally {
            db.close()
        }
    }

    /** صرف خامات لبئر: بيخصم من المخزن الأصناف اللي مصدرها المخزن بس. */
    fun invIssue(ctx: Context, json: String): String {
        val d = JSONObject(json)
        val contractor = d.optString("contractor").trim().ifEmpty { UNDEFINED }
        val wellId = d.optInt("well_id", 0)
        val lines = d.optJSONArray("lines") ?: JSONArray()
        val db = open(ctx)
        try {
            db.beginTransaction()
            val wellOk = db.rawQuery("SELECT 1 FROM wells WHERE id=?", arrayOf(wellId.toString())).use { it.moveToNext() }
            if (!wellOk) {
                db.endTransaction()
                return err("اختر بئراً من القائمة أولاً.")
            }
            val byId = items(db).associateBy { it.id }
            val use = mutableListOf<Array<Any>>() // it, qty, source, cost
            var orgCost = 0.0
            for (i in 0 until lines.length()) {
                val ln = lines.optJSONObject(i) ?: continue
                val it = byId[ln.optInt("id", 0)] ?: continue
                val qty = num(ln.opt("qty")) ?: run {
                    db.endTransaction()
                    return err("الكمية غير صحيحة للصنف: " + it.nameAr)
                }
                val src = ln.optString("source")
                if (src != SRC_STORE && src != SRC_VILLAGE) {
                    db.endTransaction()
                    return err("الكمية غير صحيحة للصنف: " + it.nameAr)
                }
                if (src == SRC_STORE && it.stock + 1e-9 < qty) {
                    db.endTransaction()
                    return err("الرصيد غير كافٍ للصنف: ${it.nameAr} (المتاح: ${store(it.stock)} | المطلوب: ${store(qty)})")
                }
                val cost = if (src == SRC_STORE) store(qty * it.price) else 0.0
                orgCost += cost
                use += arrayOf(it, qty, src, cost)
            }
            if (!use.any { (it[1] as Double) > 0 }) {
                db.endTransaction()
                return err("أدخل كمية لصنف واحد على الأقل.")
            }
            db.execSQL(
                "INSERT INTO inv_issues (well_id,contractor,date,org_cost) VALUES (?,?,?,?)",
                arrayOf<Any?>(wellId, contractor, now(), store(orgCost))
            )
            val iid = db.rawQuery("SELECT last_insert_rowid()", null).use { c -> c.moveToNext(); c.getInt(0) }
            for (row in use) {
                val it = row[0] as Item
                val qty = row[1] as Double
                val src = row[2] as String
                val cost = row[3] as Double
                if (qty <= 0) continue
                if (src == SRC_STORE) {
                    val left = store(it.stock - qty)
                    db.execSQL(
                        "UPDATE inv_items SET stock=? WHERE id=?",
                        arrayOf<Any?>(if (kotlin.math.abs(left) < 1e-9) 0.0 else left, it.id)
                    )
                    touch(db, "inv_items", it.id, "stock")
                }
                db.execSQL(
                    "INSERT INTO inv_issue_items (issue_id,item_id,name_ar,name_en,unit,qty,source,cost) VALUES (?,?,?,?,?,?,?,?)",
                    arrayOf<Any?>(iid, it.id, it.nameAr, it.nameEn, it.unit, store(qty), src, cost)
                )
            }
            db.setTransactionSuccessful()
            db.endTransaction()
            return ok("id" to iid, "org_cost" to store(orgCost))
        } catch (e: Exception) {
            try { db.endTransaction() } catch (_: Exception) {}
            return err("تعذّر الحفظ: " + (e.message ?: ""))
        } finally {
            db.close()
        }
    }

    // ======================= قائمة الانتظار =======================

    fun waitJson(ctx: Context): String {
        val arr = JSONArray()
        open(ctx).use { db ->
            db.rawQuery(
                "SELECT w.id,w.village,w.area,w.visit_date,w.visited_by,w.imam,w.imam_phone," +
                    "w.guide_phone,w.priority,w.notes,w.well_id,w.converted_at,x.well_name,x.well_no " +
                    "FROM waitlist w LEFT JOIN wells x ON x.id=w.well_id " +
                    "ORDER BY (w.converted_at IS NOT NULL),(w.priority IS NULL),w.priority,w.id",
                null
            ).use { c ->
                while (c.moveToNext()) {
                    arr.put(
                        JSONObject()
                            .put("id", c.getInt(0)).put("village", c.getString(1) ?: "")
                            .put("area", c.getString(2) ?: "").put("visit_date", c.getString(3) ?: "")
                            .put("visited_by", c.getString(4) ?: "").put("imam", c.getString(5) ?: "")
                            .put("imam_phone", c.getString(6) ?: "").put("guide_phone", c.getString(7) ?: "")
                            .put("priority", if (c.isNull(8)) JSONObject.NULL else c.getInt(8))
                            .put("notes", c.getString(9) ?: "")
                            .put("well_id", if (c.isNull(10)) JSONObject.NULL else c.getInt(10))
                            .put("converted_at", c.getString(11) ?: JSONObject.NULL)
                            .put("well_name", c.getString(12) ?: "").put("well_no", c.getString(13) ?: "")
                    )
                }
            }
        }
        return arr.toString()
    }

    fun waitAdd(ctx: Context, json: String): String {
        val d = JSONObject(json)
        val rec = HashMap<String, String?>()
        for (k in WAIT_TEXT) rec[k] = d.optString(k, "").trim().ifEmpty { null }
        if (rec["village"].isNullOrEmpty()) return err("اسم القرية مطلوب.")
        val vd = d.optString("visit_date", "").trim()
        if (vd.isNotEmpty() && !Regex("^\\d{4}-\\d{2}-\\d{2}$").matches(vd)) return err("تاريخ الزيارة غير صحيح.")
        var pr: Int? = null
        val prRaw = d.optString("priority", "").trim()
        if (prRaw.isNotEmpty()) {
            val n = num(prRaw) ?: return err("الأولوية رقم من 1 إلى 10.")
            if (n < 1 || n > 10 || n != floor(n)) return err("الأولوية رقم من 1 إلى 10.")
            pr = n.toInt()
        }
        open(ctx).use { db ->
            db.execSQL(
                "INSERT INTO waitlist (village,area,visit_date,visited_by,imam,imam_phone,guide_phone,priority,notes) " +
                    "VALUES (?,?,?,?,?,?,?,?,?)",
                arrayOf<Any?>(
                    rec["village"], rec["area"], vd.ifEmpty { null }, rec["visited_by"], rec["imam"],
                    rec["imam_phone"], rec["guide_phone"], pr, rec["notes"]
                )
            )
            val id = db.rawQuery("SELECT last_insert_rowid()", null).use { c -> c.moveToNext(); c.getInt(0) }
            return ok("id" to id)
        }
    }

    fun waitConvert(ctx: Context, json: String): String {
        val d = JSONObject(json)
        val wid = d.optInt("id", 0)
        val wellId = d.optInt("well_id", 0)
        open(ctx).use { db ->
            val existsWell = db.rawQuery("SELECT 1 FROM wells WHERE id=?", arrayOf(wellId.toString())).use { it.moveToNext() }
            if (!existsWell) return err("البئر غير موجود.")
            db.execSQL(
                "UPDATE waitlist SET well_id=?, converted_at=? WHERE id=? AND converted_at IS NULL",
                arrayOf<Any?>(wellId, now(), wid)
            )
            val changed = db.rawQuery("SELECT changes()", null).use { c -> c.moveToNext(); c.getInt(0) }
            if (changed == 0) return err("السطر متحول قبل كده أو غير موجود.")
            touch(db, "waitlist", wid, "well_id", "converted_at")
        }
        return ok()
    }
}
