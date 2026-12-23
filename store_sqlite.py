# -*- coding: utf-8 -*-
"""طبقة البيانات: SQLite المحلية (data/wells.db) — نفس واجهة store.py القديم، بس على قاعدة محلية.

دي طبقة البيانات الوحيدة دلوقتي (مسار Firestore اتشال خلاص: store.py اتنقل لـ legacy/store_firestore.py). الهدف: الموقع يشتغل على جهاز واحد
(ويندوز) ويقرأ ويكتب في data/wells.db مباشرة، من غير فايربيز ولا إنترنت.

كل "مستند" في النسخة القديمة بقى صف في جدول، ورقمه n هو نفسه id الصف.
الحذف هنا حقيقي (DELETE) مش ناعم، لأن القاعدة محلية وجهاز واحد.
"""
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import sqlite3

BASE = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.environ.get("WELLS_DB") or os.path.join(BASE, "data", "wells.db")

# داتا البداية (بتروح مع الزيب باسم مختلف): بتتنسخ مرة واحدة بس لما مفيش داتا خالص.
# أي داتا موجودة على الكمبيوتر مبتتلمسش أبدًا.
SEED_DB = os.path.join(BASE, "data", "wells-seed.db")




def clean_null_text():
    """مرة واحدة: أي نص "null" قديم بيتحول لقيمة فاضية، بعد نسخة أمان من الداتا."""
    if not os.path.exists(DB_PATH):
        return 0
    con = sqlite3.connect(DB_PATH)
    try:
        tables = [r[0] for r in con.execute(
            "select name from sqlite_master where type='table' and name not like 'sqlite_%'")]
        targets = []
        for t in tables:
            for r in con.execute("PRAGMA table_info(%s)" % t):
                col, typ = r[1], (r[2] or "").upper()
                if "TEXT" in typ or not typ:
                    targets.append((t, col))
        found = 0
        for t, col in targets:
            found += con.execute(
                "select count(*) from %s where lower(trim(%s)) in ('null','') and %s is not null" % (t, col, col)).fetchone()[0]
        if not found:
            return 0
        bak = DB_PATH + ".bak-nullclean-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            shutil.copy2(DB_PATH, bak)
        except OSError:
            return 0
        for t, col in targets:
            con.execute("update %s set %s=NULL where %s is not null and lower(trim(%s)) in ('null','')" % (t, col, col, col))
        con.commit()
        return found
    finally:
        con.close()




UPPER_COLS = {
    "wells": ["imam", "village", "area"],
    "waitlist": ["village", "area", "imam"],
}


def upper_names():
    """مرة واحدة: أسماء الأعلام تتحول كابيتال في الداتا القديمة، بعد نسخة أمان.
    upper() في SQLite بتغيّر الحروف اللاتينية بس، فالعربي مش بيتأثر."""
    if not os.path.exists(DB_PATH):
        return 0
    con = sqlite3.connect(DB_PATH)
    try:
        found = 0
        for t, cols in UPPER_COLS.items():
            have = [r[1] for r in con.execute("PRAGMA table_info(%s)" % t)]
            for c in [x for x in cols if x in have]:
                found += con.execute(
                    "select count(*) from %s where %s is not null and %s <> upper(%s)" % (t, c, c, c)
                ).fetchone()[0]
        if not found:
            return 0
        bak = DB_PATH + ".bak-uppernames-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            shutil.copy2(DB_PATH, bak)
        except OSError:
            return 0
        for t, cols in UPPER_COLS.items():
            have = [r[1] for r in con.execute("PRAGMA table_info(%s)" % t)]
            for c in [x for x in cols if x in have]:
                con.execute("update %s set %s = upper(%s) where %s is not null and %s <> upper(%s)"
                            % (t, c, c, c, c, c))
        con.commit()
        return found
    finally:
        con.close()

def _upper_val(field, v):
    """أسماء الأعلام تتحول كابيتال وقت الاسترجاع كمان (العربي مش بيتأثر)."""
    if isinstance(v, str) and field in ("imam", "village", "area"):
        return v.upper()
    return v




def _parse_loc_one(v):
    """يقرأ الموقع عشري أو درجة/دقيقة/ثانية ويرجّع (lat, lng) أو None."""
    import re as _re
    t = "" if v is None else str(v).strip()
    if not t or t.lower() == "null":
        return None
    m = _re.match(r"^(-?\d+(?:\.\d+)?)\s*[, ]\s*(-?\d+(?:\.\d+)?)$", t)
    if m:
        la, lo = float(m.group(1)), float(m.group(2))
        if abs(la) <= 90 and abs(lo) <= 180:
            return (la, lo)
        return None
    pat = _re.compile(r"(-?\d+(?:\.\d+)?)\s*(?:°|deg|d)?\s*(?:(\d+(?:\.\d+)?)\s*(?:'|′|m)?\s*)?"
                      r"(?:(\d+(?:\.\d+)?)\s*(?:\"|″|s)?\s*)?([NSEW])", _re.I)
    parts = pat.findall(t)
    if len(parts) < 2:
        return None

    def one(x):
        val = abs(float(x[0])) + (float(x[1] or 0) / 60) + (float(x[2] or 0) / 3600)
        if x[3].upper() in ("S", "W"):
            return -val
        if float(x[0]) < 0:
            return -val
        return val

    a, b = one(parts[0]), one(parts[1])
    la, lo = (a, b) if parts[0][3].upper() in ("N", "S") else (b, a)
    if abs(la) > 90 or abs(lo) > 180:
        return None
    return (la, lo)


def _parse_loc(v):
    """نفس القراءة، وكمان أرقام بفاصلة عشرية (5,05575) بتتحول وتتقرأ تاني."""
    pt = _parse_loc_one(v)
    if pt is not None:
        return pt
    raw = "" if v is None else str(v)
    fixed = re.sub(r"(\d),(\d)", r"\1.\2", raw)
    return _parse_loc_one(fixed) if fixed != raw else None


def normalize_locations():
    """مرة واحدة: أي إحداثيات متخزنة بدقايق وثواني تتحول لعشري، مع نسخة أمان وتقرير
    بالقيم اللي مش مفهومة (بتتساب زي ما هي)."""
    if not os.path.exists(DB_PATH):
        return {"changed": 0, "unknown": []}
    con = sqlite3.connect(DB_PATH)
    try:
        rows = con.execute("select id, well_no, well_name, location from wells").fetchall()
        todo, unknown = [], []
        for wid, no, name, loc in rows:
            if loc is None or str(loc).strip() == "" or str(loc).strip().lower() == "null":
                continue
            pt = _parse_loc(loc)
            if pt is None:
                unknown.append("بئر %s — %s: %s" % (no or wid, name or "", loc))
                continue
            new = "%s, %s" % (round(pt[0], 6), round(pt[1], 6))
            if new != str(loc).strip():
                todo.append((new, wid))
        if not todo and not unknown:
            return {"changed": 0, "unknown": []}
        bak = DB_PATH + ".bak-locations-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            shutil.copy2(DB_PATH, bak)
        except OSError:
            return {"changed": 0, "unknown": []}
        # أوقات الخانات بتتكتب UTC زي كل أوقات المزامنة (التوقيت المحلي بيكسر المقارنة)
        now_ts = _now_iso()
        for new, wid in todo:
            row = con.execute("select ifnull(ftimes,'{}') from wells where id=?", (wid,)).fetchone()
            try:
                ft = json.loads((row[0] if row else "") or "{}")
                if not isinstance(ft, dict):
                    ft = {}
            except (TypeError, ValueError):
                ft = {}
            ft["location"] = now_ts        # عشان القيمة العشرية الجديدة تكسب على التليفون
            con.execute("update wells set location=?, updated_at=?, ftimes=? where id=?",
                        (new, now_ts, json.dumps(ft, ensure_ascii=False), wid))
        con.commit()
        if unknown:
            rep = os.path.join(os.path.dirname(DB_PATH), "location-report-" +
                               dt.datetime.now().strftime("%Y%m%d-%H%M%S") + ".txt")
            try:
                with open(rep, "w", encoding="utf-8") as fh:
                    fh.write("\n".join(unknown))
            except OSError:
                pass
        return {"changed": len(todo), "unknown": unknown}
    finally:
        con.close()

def _no_null(v):
    """أي قيمة جاية من نسخة احتياطية: النص "null" بيتحول لفاضي."""
    if isinstance(v, str) and v.strip().lower() == "null":
        return None
    return v

def _seed_if_missing():
    if os.path.exists(DB_PATH) or not os.path.exists(SEED_DB):
        return False
    try:
        os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
        shutil.copy2(SEED_DB, DB_PATH)
        return True
    except OSError:
        return False

_seed_if_missing()
try:
    clean_null_text()
    upper_names()
    normalize_locations()
except Exception:
    pass



_seed_if_missing()

WELLS, WAIT, INV, PUR, ISS = "wells", "waitlist", "inventory", "purchases", "issues"
COLLECTIONS = [WELLS, WAIT, INV, PUR, ISS]

WELL_FIELDS = ["imam", "village", "area", "well_name", "well_no", "imam_phone", "location",
               "cycle", "start_date", "open_date", "depth", "last_visit", "deputy_phone",
               "mayor_phone", "notes", "broken"]
WAIT_FIELDS = ["village", "area", "visit_date", "visited_by", "guide_name", "imam", "imam_phone",
               "guide_phone", "priority", "notes", "well_id", "converted_at"]
INV_FIELDS = ["name_ar", "name_en", "unit", "qty_per_well", "price", "stock"]

TABLE = {WELLS: "wells", WAIT: "waitlist", INV: "inv_items", PUR: "inv_purchases", ISS: "inv_issues"}
PREFIX = {WELLS: "well", WAIT: "wait", INV: "item", PUR: "purch", ISS: "issue"}


# ===================== أدوات =====================



def _now_iso():
    """وقت التعديل بصيغة ISO بتوقيت UTC (نفس توقيت التطبيق، فيقارن نصيًا صح)."""
    return dt.datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")


_MIGRATED = False

# بذرة أوقات الخانات للصفوف القديمة (نفس القيمة على الطرفين، فأول تعديل حقيقي بيكسب)
SEED_FTIME = "2026-01-01T00:00:00"


def _ft_load(row):
    """أوقات الخانات لصف (JSON نص) كقاموس."""
    try:
        v = json.loads((row or {}).get("ftimes") or "{}")
        return v if isinstance(v, dict) else {}
    except (TypeError, ValueError, AttributeError):
        return {}


def _ft_dump(ft):
    return json.dumps({k: v for k, v in (ft or {}).items() if v}, ensure_ascii=False, sort_keys=True)


def _migrate_columns():
    """يضيف أعمدة الحذف الناعم ووقت التعديل واسم المرشد لو ناقصة (مرة واحدة)."""
    global _MIGRATED
    if _MIGRATED:
        return
    try:
        normalize_int_columns()
    except Exception:
        pass
    # السجل بقى في الذاكرة: لو قاعدة قديمة فيها جدول sync_log بنشيله (الجدول ده
    # مالوش أي داتا غير سطور السجل، فحذفه مش بيلمس أي بياتا تانية).
    try:
        con = sqlite3.connect(DB_PATH, timeout=15)
        con.execute("DROP TABLE IF EXISTS sync_log")
        con.commit()
        con.close()
    except sqlite3.Error:
        pass
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    try:
        for coll in SYNC_FIELDS:
            t = TABLE[coll]
            cols = [r[1] for r in con.execute("PRAGMA table_info(%s)" % t)]
            if not cols:
                continue
            for name, ddl in (("deleted", "INTEGER NOT NULL DEFAULT 0"),
                              ("deleted_at", "TEXT"),
                              ("broken", "INTEGER NOT NULL DEFAULT 0"),
                              ("updated_at", "TEXT")):
                if name not in cols:
                    con.execute("ALTER TABLE %s ADD COLUMN %s %s" % (t, name, ddl))
            if coll == WAIT and "guide_name" not in cols:
                con.execute("ALTER TABLE waitlist ADD COLUMN guide_name TEXT")
            if "ftimes" not in cols:
                con.execute("ALTER TABLE %s ADD COLUMN ftimes TEXT" % t)
                seed_ts = SEED_FTIME
                for row in con.execute("select * from %s" % t).fetchall():
                    d = dict(row)
                    ts = seed_ts
                    ft = {f: ts for f in SYNC_FIELDS[coll] if str(d.get(f) or "").strip()}
                    con.execute("update %s set ftimes=? where id=?" % t,
                                (json.dumps(ft, ensure_ascii=False), d["id"]))
        con.commit()
        _MIGRATED = True
    finally:
        con.close()


def _con():
    _migrate_columns()
    con = sqlite3.connect(DB_PATH, timeout=15)
    con.row_factory = sqlite3.Row
    return con


# ===================== سجل المزامنة =====================

FIELD_LABELS = {
    "imam": "اسم الإمام", "village": "اسم القرية", "area": "اسم الحي", "well_name": "اسم البئر",
    "well_no": "رقم البئر", "imam_phone": "رقم هاتف الإمام", "location": "الموقع",
    "cycle": "دورة المرور", "start_date": "تاريخ الحفر", "open_date": "تاريخ الافتتاح",
    "depth": "العمق", "last_visit": "تاريخ آخر مرور", "deputy_phone": "رقم النائب",
    "mayor_phone": "رقم العمدة", "notes": "ملاحظات",
    "visit_date": "تاريخ الزيارة", "visited_by": "مَن قام بالزيارة",
    "guide_phone": "رقم هاتف المرشد", "priority": "الأولوية",
    "name_ar": "اسم الصنف", "name_en": "الاسم الإنجليزي", "unit": "الوحدة",
    "qty_per_well": "الكمية للبئر", "price": "السعر", "stock": "الرصيد",
    "date": "التاريخ", "kind": "النوع", "wells_count": "عدد الآبار", "supplier": "المورد",
    "note": "ملاحظة", "total_cost": "التكلفة", "contractor": "المقاول",
    "org_cost": "تكلفة المؤسسة", "well_id": "البئر", "converted_at": "تاريخ التحويل",
}



def _is_blank(v):
    return v is None or str(v).strip() == "" or str(v).strip().lower() == "null"


def _new_row_log(coll, row, fields, ts, batch):
    """سطر لكل خانة اتكتبت في صف جديد: من فارغ، إلى القيمة، اتجاه رفع."""
    out = []
    title = row_title(coll, row)
    for f in fields:
        if f not in row:
            continue
        v = row.get(f)
        if _is_blank(v):
            continue
        out.append({
            "ts": ts, "batch": batch, "device": "app", "coll": coll,
            "title": title, "field": f, "old": "", "new": str(v),
            "direction": "up", "status": "ok", "reason": "",
        })
    return out


def _changed_row_log(coll, before, after, fields, ts, batch):
    """سطر لكل خانة اتغيّرت بين نسختين من نفس الصف."""
    out = []
    before = before or {}
    after = after or {}
    title = row_title(coll, after)
    for f in fields:
        if f not in after:
            continue
        old_v, new_v = before.get(f), after.get(f)
        if _same_val(old_v, new_v):
            continue
        out.append({
            "ts": ts, "batch": batch, "device": "app", "coll": coll,
            "title": title, "field": f,
            "old": "" if old_v is None else str(old_v),
            "new": "" if new_v is None else str(new_v),
            "direction": "up", "status": "ok", "reason": "",
        })
    return out


def row_title(coll, row):
    """عنوان الصف في السجل: بئر 230 — زيد بن حارثة / صنف — أسمنت ..."""
    r = row or {}
    if coll == WELLS:
        no = str(r.get("well_no") or "").strip()
        nm = str(r.get("well_name") or "").strip()
        vil = str(r.get("village") or "").strip()
        if no and nm:
            return "بئر %s — %s" % (no, nm)
        if no:
            return "بئر %s" % no + (" — %s" % (nm or vil) if (nm or vil) else "")
        if nm:
            return "بئر — %s" % nm + (" — %s" % vil if vil else "")
        if vil:
            return "بئر — %s" % vil
        return "بئر بدون رقم"
    if coll == WAIT:
        return "قائمة الانتظار — %s" % (str(r.get("village") or "").strip() or "قرية")
    if coll == INV:
        return "المخزن — %s" % (str(r.get("name_ar") or "").strip() or "صنف")
    if coll == PUR:
        return "عملية شراء — %s" % (str(r.get("date") or "").strip() or "")
    if coll == ISS:
        return "عملية صرف — %s" % (str(r.get("date") or "").strip() or "")
    return "صف"


# سجل المزامنة للجلسة الحالية بس: في الذاكرة، مش في القاعدة.
# بيتفضّى أول ما البرنامج يتقفل ويتفتح، وبيحتفظ بآخر عملية مزامنة واحدة.
_SESSION_LOG = {"batch": "", "ts": "", "rows": []}


def log_tail(limit=200):
    """آخر عملية مزامنة في الجلسة الحالية (مفيش أي سجل محفوظ على القرص)."""
    if not _SESSION_LOG.get("rows"):
        return {"batches": []}
    return {"batches": [{"batch": _SESSION_LOG["batch"], "ts": _SESSION_LOG["ts"],
                         "rows": list(_SESSION_LOG["rows"])}]}


def log_batch(batch):
    """سطور عملية المزامنة لو هي نفس اللي في الجلسة، غير كده فاضي."""
    if not _SESSION_LOG.get("rows"):
        return []
    if batch and str(batch) != str(_SESSION_LOG.get("batch") or ""):
        return []
    return list(_SESSION_LOG["rows"])


def _log_insert(con, rows):
    """بيخزّن سطور آخر عملية مزامنة في الذاكرة بس (الجلسة الحالية)."""
    global _SESSION_LOG
    out, batch, ts = [], "", ""
    for r in rows:
        batch = batch or str(r.get("batch") or "")
        ts = ts or str(r.get("ts") or "")
        out.append({
            "title": r.get("title") or "",
            "field": FIELD_LABELS.get(r.get("field"), r.get("field") or ""),
            "old": r.get("old") or "", "new": r.get("new") or "",
            "direction": r.get("direction") or "",
            "status": r.get("status") or "ok",
            "reason": r.get("reason") or "",
            "device": r.get("device") or "site",
        })
    if out:
        _SESSION_LOG = {"batch": batch, "ts": ts, "rows": out}


def db():
    """موجودة للتوافق بس (الكود القديم بينده store.db())."""
    return _con()


def _now():
    return dt.datetime.now(dt.timezone.utc)


def _rows(sql, args=()):
    con = _con()
    try:
        return [dict(r) for r in con.execute(sql, args)]
    finally:
        con.close()


def _row(sql, args=()):
    r = _rows(sql, args)
    return r[0] if r else None


def _write(sql, args=()):
    con = _con()
    try:
        cur = con.execute(sql, args)
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def _write_many(sql, seq):
    con = _con()
    try:
        con.executemany(sql, seq)
        con.commit()
    finally:
        con.close()


def _uid(coll, n):
    return "%s-%d" % (PREFIX[coll], int(n))


def _num(uid):
    """'well-12' -> 12"""
    try:
        return int(str(uid).split("-")[-1])
    except (TypeError, ValueError):
        return 0


def _clean_out(d):
    d = dict(d)
    d["id"] = int(d.pop("id"))
    d["uid"] = _uid(WELLS, d["id"]) if False else d.get("uid")
    return d


# ===================== الآبار =====================

def wells(include_deleted=False):
    sql = "select * from wells" + ("" if include_deleted else " where ifnull(deleted,0)=0") + " order by id"
    out = []
    for r in _rows(sql):
        r["id"] = int(r["id"])
        out.append(r)
    return out


def well(uid):
    wid = _num(uid)
    r = _row("select * from wells where id=?", (wid,))
    if r:
        r["id"] = int(r["id"])
    return r


def stamp(coll, n, fields):
    """يسجّل وقت تعديل الخانات اللي اتغيّرت من الموقع، عشان المزامنة تعرف مين الأحدث."""
    if not fields:
        return
    t = TABLE[coll]
    row = _row("select ftimes from %s where id=?" % t, (int(n),))
    if row is None:
        return
    ft, now = _ft_load(row), _now_iso()
    ft.update({f: now for f in fields})
    _write("update %s set ftimes=?, updated_at=? where id=?" % t, (_ft_dump(ft), now, int(n)))


def add_well(vals, uid=None, n=None):
    """يضيف بئر. لو اتبعت رقم (تراجع عن حذف) بيستخدمه."""
    cols = [f for f in WELL_FIELDS if f in (vals or {})]
    data = {f: vals.get(f) for f in cols}
    wid = int(n or _num(uid) or 0)
    if wid:
        exists = _row("select id from wells where id=?", (wid,))
        if exists:
            return well(_uid(WELLS, wid))
        data["id"] = wid
    con = _con()
    try:
        names = ",".join(data.keys())
        marks = ",".join("?" * len(data))
        cur = con.execute("insert into wells (%s) values (%s)" % (names, marks), tuple(data.values()))
        con.commit()
        return well(_uid(WELLS, cur.lastrowid))
    finally:
        con.close()


def save_well(uid, vals):
    wid = _num(uid)
    old = _row("select * from wells where id=?", (wid,)) or {}
    vals = dict(vals or {})
    # البئر اللي مبقاش مفتوح (اتشال تاريخ الافتتاح) مالوش «عاطل»: العلم بيتشال مع التواريخ
    if "open_date" in vals and not str(vals.get("open_date") or "").strip():
        vals["broken"] = 0
    changed = [f for f in WELL_FIELDS
               if f in (vals or {}) and str(old.get(f) if old.get(f) is not None else "")
               != str(vals.get(f) if vals.get(f) is not None else "")]
    sets, args = [], []
    for f in WELL_FIELDS:
        if f in (vals or {}):
            sets.append("%s=?" % f)
            args.append(vals.get(f))
    if sets:
        args.append(wid)
        _write("update wells set %s where id=?" % ",".join(sets), tuple(args))
    stamp(WELLS, wid, changed)
    return well(_uid(WELLS, wid))


def delete_well(uid):
    """حذف ناعم: الصف بيفضل بشاهد حذف عشان الحذف ينتشر للمزامنة (التليفون يمسحه)."""
    now = _now_iso()
    _write("update wells set deleted=1, deleted_at=?, updated_at=? where id=?",
           (now, now, _num(uid)))


def well_index():
    return {int(r["id"]): r for r in _rows("select * from wells")}


def _find(coll, n):
    """صف بالرقم اللي الموقع شايفه، بشكل فيه uid و n زي القديم."""
    t = TABLE.get(coll)
    if not t:
        return None
    r = _row("select * from %s where id=?" % t, (int(n),))
    if not r:
        return None
    r["id"] = int(r["id"])
    r["n"] = r["id"]
    r["uid"] = _uid(coll, r["id"])
    return r


def find_any(coll, n):
    return _find(coll, n)


# ===================== قائمة الانتظار =====================

def waitlist(include_deleted=False):
    rows = _rows("select * from waitlist" + ("" if include_deleted else " where ifnull(deleted,0)=0"))
    idx = well_index()
    out = []
    for r in rows:
        r["id"] = int(r["id"])
        w = idx.get(int(r["well_id"])) if r.get("well_id") else None
        r["well_name"] = w.get("well_name") if w else None
        r["well_no"] = w.get("well_no") if w else None
        out.append(r)
    out.sort(key=lambda d: (d.get("converted_at") is not None,
                            d.get("priority") is None,
                            d.get("priority") if d.get("priority") is not None else 0,
                            d["id"]))
    return out


def wait(uid):
    r = _row("select * from waitlist where id=?", (_num(uid),))
    if r:
        r["id"] = int(r["id"])
    return r


def wait_by_id(n):
    return _find(WAIT, n)


def add_wait(rec):
    cols = [f for f in WAIT_FIELDS if f in (rec or {})]
    data = {f: rec.get(f) for f in cols}
    if not data:
        return None
    con = _con()
    try:
        names = ",".join(data.keys())
        marks = ",".join("?" * len(data))
        cur = con.execute("insert into waitlist (%s) values (%s)" % (names, marks), tuple(data.values()))
        con.commit()
        return cur.lastrowid
    finally:
        con.close()


def wait_convert(n, well_n):
    w = _row("select * from wells where id=?", (int(well_n),))
    if not w:
        return False
    _write("update waitlist set well_id=?, converted_at=? where id=? and (converted_at is null or converted_at='')",
           (int(well_n), dt.datetime.now().strftime("%Y-%m-%d %H:%M"), int(n)))
    return True


def wait_unconvert(n):
    _write("update waitlist set well_id=null, converted_at=null where id=?", (int(n),))
    return True


# ===================== المخزن =====================

def items(include_deleted=False):
    sql = "select * from inv_items" + ("" if include_deleted else " where ifnull(deleted,0)=0") + " order by id"
    out = []
    for r in _rows(sql):
        r["id"] = int(r["id"])
        out.append(r)
    return out


def set_price(n, price):
    _write("update inv_items set price=? where id=?", (price, int(n)))
    stamp(INV, n, ["price"])
    return True


def _purchase_items(pid):
    return _rows("select * from inv_purchase_items where purchase_id=? order by id", (pid,))


def _issue_items(iid):
    return _rows("select * from inv_issue_items where issue_id=? order by id", (iid,))


def purchase(kind, supplier, note, wells_count=0, lines=None):
    """تسجيل مشتريات: أطقم كاملة (wells_count) أو أصناف ناقصة (lines={n: qty})."""
    all_items = {int(i["id"]): i for i in items()}
    bought, total = [], 0.0
    if kind == "partial":
        for n, qty in (lines or {}).items():
            it = all_items.get(int(n))
            if not it:
                continue
            cost = round(float(qty) * float(it.get("price") or 0), 6)
            bought.append((int(n), it, float(qty), cost))
            total += cost
        if not bought:
            return None, "أدخل كمية لصنف واحد على الأقل."
    else:
        for n, it in all_items.items():
            added = round(float(it.get("qty_per_well") or 0) * float(wells_count or 0), 6)
            if added <= 0:
                continue
            cost = round(added * float(it.get("price") or 0), 6)
            bought.append((n, it, added, cost))
            total += added * float(it.get("price") or 0)
        if not bought:
            return None, "مفيش أصناف في المخزن."
    total = round(total, 6)
    date = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    pid = _write("insert into inv_purchases (date,kind,wells_count,supplier,note,total_cost) values (?,?,?,?,?,?)",
                 (date, kind, int(wells_count or 0), supplier, note, total))
    rows = [(pid, n, it.get("name_ar"), it.get("unit"), qty, cost) for n, it, qty, cost in bought]
    _write_many("insert into inv_purchase_items (purchase_id,item_id,name_ar,unit,qty,cost) values (?,?,?,?,?,?)", rows)
    for n, it, qty, cost in bought:
        _write("update inv_items set stock=? where id=?",
               (round(float(it.get("stock") or 0) + qty, 6), n))
        stamp(INV, n, ["stock"])
    return pid, total


def issue(well_n, contractor, lines):
    """صرف خامات لبئر: lines=[{id, qty, source}]."""
    w = _row("select * from wells where id=?", (int(well_n),))
    if not w:
        return None, "اختر بئراً من القائمة أولاً."
    all_items = {int(i["id"]): i for i in items()}
    out, org_cost = [], 0.0
    for ln in (lines or []):
        it = all_items.get(int(ln.get("id") or 0))
        if not it:
            continue
        qty = float(ln.get("qty") or 0)
        src = ln.get("source")
        if src == "من المخزن":
            if float(it.get("stock") or 0) + 1e-9 < qty:
                return None, ("الرصيد غير كافٍ للصنف: %s (المتاح: %s | المطلوب: %s)"
                              % (it.get("name_ar"), it.get("stock"), qty))
            cost = round(qty * float(it.get("price") or 0), 6)
        else:
            cost = 0.0
        org_cost += cost
        out.append((int(ln.get("id")), it, qty, src, cost))
    if not out:
        return None, "أدخل كمية لصنف واحد على الأقل."
    org_cost = round(org_cost, 6)
    date = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    iid = _write("insert into inv_issues (well_id,contractor,date,org_cost) values (?,?,?,?)",
                 (int(well_n), contractor, date, org_cost))
    rows = [(iid, n, it.get("name_ar"), it.get("name_en"), it.get("unit"), qty, src, cost)
            for n, it, qty, src, cost in out]
    _write_many("insert into inv_issue_items (issue_id,item_id,name_ar,name_en,unit,qty,source,cost) "
                "values (?,?,?,?,?,?,?,?)", rows)
    for n, it, qty, src, cost in out:
        if src == "من المخزن":
            left = round(float(it.get("stock") or 0) - qty, 6)
            _write("update inv_items set stock=? where id=?", (0 if abs(left) < 1e-9 else left, n))
            stamp(INV, n, ["stock"])
    return iid, org_cost


def purchases(include_deleted=False):
    sql = "select * from inv_purchases" + ("" if include_deleted else " where ifnull(deleted,0)=0") + " order by id desc"
    out = []
    for r in _rows(sql):
        r["id"] = int(r["id"])
        r["items"] = _purchase_items(r["id"])
        out.append(r)
    return out


def issues(include_deleted=False):
    sql = "select * from inv_issues" + ("" if include_deleted else " where ifnull(deleted,0)=0") + " order by id"
    out = []
    for r in _rows(sql):
        r["id"] = int(r["id"])
        r["items"] = _issue_items(r["id"])
        out.append(r)
    return out


# ===================== النسخ الاحتياطي =====================

def dump():
    return {
        "wells": wells(),
        "waitlist": waitlist(),
        "inventory": items(),
        "purchases": purchases(),
        "issues": issues(),
    }


def counts():
    return {
        WELLS: len(_rows("select id from wells")),
        WAIT: len(_rows("select id from waitlist")),
        INV: len(_rows("select id from inv_items")),
        PUR: len(_rows("select id from inv_purchases")),
        ISS: len(_rows("select id from inv_issues")),
    }


def restore(data):
    con = _con()
    try:
        for t in ("inv_issue_items", "inv_issues", "inv_purchase_items", "inv_purchases", "inv_items", "waitlist", "wells"):
            con.execute("delete from %s" % t)
        con.commit()
    finally:
        con.close()
    for r in (data.get("wells") or []):
        r = dict(r)
        wid = int(r.get("id") or r.get("n") or 0) or None
        vals = {f: _upper_val(f, _no_null(r.get(f))) for f in WELL_FIELDS}
        if wid:
            vals["id"] = wid
        add_well(vals, n=wid)
    for r in (data.get("waitlist") or []):
        r = dict(r)
        wid = int(r.get("id") or r.get("n") or 0) or None
        vals = {f: _upper_val(f, _no_null(r.get(f))) for f in WAIT_FIELDS}
        if wid:
            vals["id"] = wid
        add_wait(vals)
    for r in (data.get("inventory") or []):
        r = dict(r)
        iid = int(r.get("id") or r.get("n") or 0)
        vals = {f: r.get(f) for f in INV_FIELDS}
        if iid:
            vals["id"] = iid
        con = _con()
        try:
            names = ",".join(vals.keys())
            marks = ",".join("?" * len(vals))
            con.execute("insert into inv_items (%s) values (%s)" % (names, marks), tuple(vals.values()))
            con.commit()
        finally:
            con.close()
    for r in (data.get("purchases") or []):
        r = dict(r)
        pid = _write("insert into inv_purchases (date,kind,wells_count,supplier,note,total_cost) values (?,?,?,?,?,?)",
                     (r.get("date"), r.get("kind"), int(r.get("wells_count") or 0), r.get("supplier"),
                      r.get("note"), r.get("total_cost")))
        rows = [(pid, it.get("item_id"), it.get("name_ar"), it.get("unit"), it.get("qty"), it.get("cost"))
                for it in (r.get("items") or [])]
        if rows:
            _write_many("insert into inv_purchase_items (purchase_id,item_id,name_ar,unit,qty,cost) "
                        "values (?,?,?,?,?,?)", rows)
    for r in (data.get("issues") or []):
        r = dict(r)
        iid = _write("insert into inv_issues (well_id,contractor,date,org_cost) values (?,?,?,?)",
                     (int(r.get("well_id") or 0), r.get("contractor"), r.get("date"), r.get("org_cost")))
        rows = [(iid, it.get("item_id"), it.get("name_ar"), it.get("name_en"), it.get("unit"),
                 it.get("qty"), it.get("source"), it.get("cost")) for it in (r.get("items") or [])]
        if rows:
            _write_many("insert into inv_issue_items (issue_id,item_id,name_ar,name_en,unit,qty,source,cost) "
                        "values (?,?,?,?,?,?,?,?)", rows)
    return counts()


# ===================== المزامنة مع تطبيق الأندرويد =====================

SYNC_FIELDS = {
    WELLS: WELL_FIELDS,
    WAIT: WAIT_FIELDS,
    INV: INV_FIELDS,
    PUR: ["date", "kind", "wells_count", "supplier", "note", "total_cost"],
    ISS: ["well_id", "contractor", "date", "org_cost"],
}


# ---------- تتبّع نسخة كل صف آخر مرة اتسحبت ----------
# ملف جانبي جنب الداتا (مش جدول جوه wells.db) عشان ما نغيّرش شكل القاعدة.
STATE_PATH = DB_PATH + ".sync_state.json"


def _load_state():
    try:
        with open(STATE_PATH, encoding="utf-8") as f:
            return json.load(f) or {}
    except (OSError, ValueError):
        return {}


def _save_state(state):
    tmp = STATE_PATH + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)
    os.replace(tmp, STATE_PATH)


def _canon(v):
    if isinstance(v, list):
        return [_canon(x) for x in v]
    if isinstance(v, dict):
        return {k: _canon(v[k]) for k in sorted(v)}
    if isinstance(v, float) and v == int(v):
        return int(v)
    return v


# ===================== الأرقام في القاعدة =====================
# كل عمود رقمي بيتخزن عدد صحيح: 170 مش 170.0. أي قيمة فيها كسور حقيقية بتفضل زي ما هي.
INT_COLS = {
    "wells": ("depth", "broken"),
    "waitlist": ("priority",),
    "inv_items": ("qty_per_well", "price", "stock"),
    "inv_purchases": ("total_cost", "wells_count"),
    "inv_purchase_items": ("qty", "cost"),
    "inv_issues": ("org_cost",),
    "inv_issue_items": ("qty", "cost"),
}


def _as_int(v):
    """الرقم الصحيح يرجع int (170.0 -> 170)، واللي فيه كسور يفضل زي ما هو (170.5)."""
    if isinstance(v, bool) or isinstance(v, int):
        return v
    if isinstance(v, float):
        return int(v) if v.is_integer() else v
    if isinstance(v, str):
        s = v.strip()
        if re.match(r"^-?\d+(\.\d+)?$", s):
            f = float(s)
            return int(f) if f.is_integer() else f
    return v


def _same_val(a, b):
    """مقارنة قيمة من الطرفين: 170 = 170.0 = «170» (بس «007» مش 7)."""
    if isinstance(a, str) and isinstance(b, str):
        if a == b:
            return True
        if re.match(r"^-?0\d", a) or re.match(r"^-?0\d", b):
            return False
    return _as_int(a) == _as_int(b)


def normalize_int_columns():
    """مرة واحدة (وقابلة للتكرار): الأعمدة الرقمية تتحول INTEGER جوه القاعدة نفسها،
    عشان 170 تتخزن وتتقري 170 مش 170.0، والمزامنة متفضلش تتبادل 170 و170.0.
    أي كسر حقيقي بيفضل زي ما هو — مفيش تقريب لأي قياس."""
    if not os.path.exists(DB_PATH):
        return 0
    con = sqlite3.connect(DB_PATH, timeout=15)
    try:
        plan = []
        for t, cols in INT_COLS.items():
            row = con.execute("select sql from sqlite_master where type='table' and name=?", (t,)).fetchone()
            if not row or not row[0]:
                continue
            info = con.execute("PRAGMA table_info(%s)" % t).fetchall()
            names = [r[1] for r in info]
            types = {r[1]: (r[2] or "").upper() for r in info}
            need = [c for c in cols if c in names and "INT" not in types.get(c, "")]
            if need:
                plan.append((t, names, need, row[0]))
        if not plan:
            return 0
        try:
            bak = DB_PATH + ".bak-intcols-" + dt.datetime.now().strftime("%Y%m%d-%H%M%S")
            shutil.copy2(DB_PATH, bak)
        except OSError:
            return 0
        for t, names, need, ddl in plan:
            new_ddl = ddl
            for c in need:
                new_ddl = re.sub(r"(\b%s\b\s+)(REAL|FLOAT|DOUBLE|NUMERIC|DECIMAL|TEXT)" % re.escape(c),
                                 r"\1INTEGER", new_ddl, count=1, flags=re.I)
            tmp = t + "__int"
            new_ddl = re.sub(r"(?i)CREATE\s+TABLE\s+(IF\s+NOT\s+EXISTS\s+)?[\"`\[]?%s[\"`\]]?" % re.escape(t),
                             "CREATE TABLE %s" % tmp, new_ddl, count=1)
            collist = ", ".join('"%s"' % c for c in names)
            expr = ", ".join(
                ('CASE WHEN "%s" = CAST("%s" AS INTEGER) THEN CAST("%s" AS INTEGER) ELSE "%s" END' % (c, c, c, c))
                if c in need else '"%s"' % c for c in names)
            con.execute("DROP TABLE IF EXISTS %s" % tmp)
            con.execute(new_ddl)
            con.execute("insert into %s (%s) select %s from %s" % (tmp, collist, expr, t))
            con.execute("drop table %s" % t)
            con.execute("alter table %s rename to %s" % (tmp, t))
        con.commit()
        return len(plan)
    finally:
        con.close()


def _row_hash(coll, row):
    data = {f: _canon(row.get(f)) for f in SYNC_FIELDS.get(coll, []) if f in row}
    data["_deleted"] = 1 if int(row.get("deleted") or 0) else 0
    if coll in (PUR, ISS):
        data["items"] = _canon(row.get("items") or [])
    return hashlib.sha1(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def _current_row(coll, n):
    if coll == PUR:
        rows = [r for r in purchases(True) if int(r["id"]) == int(n)]
        return rows[0] if rows else None
    if coll == ISS:
        rows = [r for r in issues(True) if int(r["id"]) == int(n)]
        return rows[0] if rows else None
    if coll == WAIT:
        rows = [r for r in waitlist(True) if int(r["id"]) == int(n)]
        return rows[0] if rows else None
    if coll == INV:
        rows = [r for r in items(True) if int(r["id"]) == int(n)]
        return rows[0] if rows else None
    return well(_uid(WELLS, n))


def _snapshot_for(coll, rows):
    out = {}
    for r in rows:
        n = int(r.get("n") if "n" in r else r.get("id"))
        out[str(n)] = _row_hash(coll, r)
    return out


def sync_pull():
    out = {}
    for coll, fields in SYNC_FIELDS.items():
        if coll == PUR:
            base = purchases(True)
        elif coll == ISS:
            base = issues(True)
        elif coll == WAIT:
            base = waitlist(True)
        elif coll == INV:
            base = items(True)
        else:
            base = wells(True)
        rows = []
        for r in base:
            row = {"n": int(r["id"])}
            for f in fields:
                if f in r:
                    row[f] = r[f]
            if coll in (PUR, ISS):
                row["items"] = r.get("items") or []
            # الحذف الناعم بيتبعت مع الصف عشان الطرف التاني يعرف إنه اتمسح
            if int(r.get("deleted") or 0):
                row["deleted"] = True
            row["deleted_at"] = r.get("deleted_at") or ""
            row["updated_at"] = r.get("updated_at") or ""
            row["ftimes"] = r.get("ftimes") or "{}"
            rows.append(row)
        out[coll] = rows
    _save_state({c: _snapshot_for(c, out.get(c) or []) for c in SYNC_FIELDS})
    return out


NATURAL_KEY = {
    WELLS: ("well_no", "village", "well_name"),
    WAIT: ("village", "area", "visit_date"),
    INV: ("name_ar", "name_en"),
    PUR: ("date", "supplier", "note"),
    ISS: ("well_id", "date", "contractor"),
}



def _has_nkey(coll, row):
    """هل الصف الجاي معاه مفتاح طبيعي كامل؟ (الآبار: رقم البئر، أو القرية + اسم البئر)"""
    if coll == WELLS:
        if str(row.get("well_no") or "").strip():
            return True
        return bool(str(row.get("village") or "").strip() and str(row.get("well_name") or "").strip())
    keys = NATURAL_KEY.get(coll, ())
    return bool(keys) and all(str(row.get(f) or "").strip() for f in keys)

def _same_record(coll, cur, doc):
    """صف جديد من غير مفتاح كامل: يتدمج في نفس الرقم بس لو فعلًا نفس السجل."""
    if not cur:
        return False
    keys = list(NATURAL_KEY.get(coll, ())) + {PUR: ["total_cost"], ISS: ["org_cost"]}.get(coll, [])
    text = lambda v: "" if v is None else str(_canon(v)).strip()
    if any(text(doc.get(f)) for f in NATURAL_KEY.get(coll, ())):
        if all(text(cur.get(f)) == text(doc.get(f)) for f in keys):
            return True
    return all(text(cur.get(f)) == text(doc.get(f)) for f in SYNC_FIELDS[coll] + ["items"])


def _table_cols(con, table):
    return [r[1] for r in con.execute("PRAGMA table_info(%s)" % table)]


def _nkey(coll, row):
    """مفتاح طبيعي بيمنع التكرار أول مزامنة.

    للآبار: رقم البئر لوحده (لأنه فريد في الداتا)؛ لو مفيش رقم، القرية + اسم البئر.
    """
    if coll == WELLS:
        no = str(row.get("well_no") or "").strip()
        if no:
            return ("no", no)
        return ("nm", str(row.get("village") or "").strip(), str(row.get("well_name") or "").strip())
    return tuple(str(row.get(f) or "").strip() for f in NATURAL_KEY.get(coll, ()))


def _max_id(con, table):
    r = con.execute("select max(id) from %s" % table).fetchone()
    return int(r[0] or 0)


def _next_id(con, table):
    return _max_id(con, table) + 1


def _norm_loc_text(v):
    """نص الموقع بأي صيغة (درجات/دقايق أو بفاصلة عشرية) -> عشري «lat, lng».
    اللي مش مفهوم بيتساب زي ما هو."""
    if v is None:
        return None
    pt = _parse_loc(v)
    if pt is None:
        return v
    return "%s, %s" % (round(pt[0], 6), round(pt[1], 6))


def _upsert(con, coll, n, doc, force_new=False, ftimes=None, stamp_now=True):
    """يكتب صف واحد. بيرجع الرقم النهائي اللي اتحفظ بيه."""
    t = TABLE[coll]
    cols = _table_cols(con, t)
    data = {k: v for k, v in doc.items() if k in cols}
    for f in INT_COLS.get(coll, ()):
        if f in data:
            data[f] = _as_int(data[f])
    # الموقع بيتخزن عشري دايماً، حتى لو جاي من التليفون بصيغة درجات ودقايق قديمة
    if coll == WELLS and data.get("location"):
        data["location"] = _norm_loc_text(data["location"])
    if "ftimes" in cols:
        before = con.execute("select ftimes from %s where id=?" % t, (n,)).fetchone()
        merged = _ft_load({"ftimes": before[0]} if before else {})
        now_ts = _now_iso()
        for f in list(data.keys()):
            if f in ("id", "updated_at", "ftimes", "deleted", "deleted_at"):
                continue
            ts = str((ftimes or {}).get(f) or "").strip()
            if not ts or ts == SEED_FTIME:
                # مفيش وقت حقيقي مع الخانة (مزامنة من التليفون): بنسيب وقتها القديم
                # أو البذرة. التعديل المباشر على الموقع هو اللي بياخد «الآن».
                merged.setdefault(f, SEED_FTIME)
                if stamp_now:
                    merged[f] = now_ts
                continue
            if ts > str(merged.get(f) or ""):
                merged[f] = ts
        data["ftimes"] = _ft_dump(merged)
    if coll == WELLS:
        # نفس القاعدة لو الصف جه من التليفون: مفيش تاريخ افتتاح = مفيش «عاطل»
        cur = con.execute("select ifnull(open_date,''), ifnull(broken,0) from wells where id=?", (n,)).fetchone()
        eff_open = data["open_date"] if "open_date" in data else (cur[0] if cur else "")
        if not str(eff_open or "").strip():
            if data.get("broken") or (cur and int(cur[1] or 0)):
                data["broken"] = 0
                if "ftimes" in cols:
                    merged = _ft_load({"ftimes": data.get("ftimes")})
                    merged["broken"] = _now_iso()
                    data["ftimes"] = _ft_dump(merged)
    if "updated_at" in cols:
        data["updated_at"] = _now_iso()
    if coll in (PUR, ISS):
        items = doc.get("items")
    else:
        items = None
    exists = con.execute("select id from %s where id=?" % t, (n,)).fetchone()
    if exists and not force_new:
        if data:
            sets = ",".join("%s=?" % k for k in data)
            con.execute("update %s set %s where id=?" % (t, sets), tuple(data.values()) + (n,))
        saved = n
    else:
        data["id"] = n
        names = ",".join(data.keys())
        marks = ",".join("?" * len(data))
        con.execute("insert into %s (%s) values (%s)" % (t, names, marks), tuple(data.values()))
        saved = n
    if coll == PUR and items is not None:
        con.execute("delete from inv_purchase_items where purchase_id=?", (saved,))
        con.executemany(
            "insert into inv_purchase_items (purchase_id,item_id,name_ar,unit,qty,cost) values (?,?,?,?,?,?)",
            [(saved, it.get("item_id"), it.get("name_ar"), it.get("unit"), it.get("qty"), it.get("cost"))
             for it in items])
    if coll == ISS and items is not None:
        con.execute("delete from inv_issue_items where issue_id=?", (saved,))
        con.executemany(
            "insert into inv_issue_items (issue_id,item_id,name_ar,name_en,unit,qty,source,cost) "
            "values (?,?,?,?,?,?,?,?)",
            [(saved, it.get("item_id"), it.get("name_ar"), it.get("name_en"), it.get("unit"),
              it.get("qty"), it.get("source"), it.get("cost")) for it in items])
    return saved


def _delete(con, coll, n, when=None):
    """حذف ناعم: الصف بيفضل بـdeleted=1 ووقت الحذف، عشان الحذف ينتشر مع المزامنة."""
    t = TABLE[coll]
    con.execute("update %s set deleted=1, deleted_at=?, updated_at=? where id=?" % t,
                (when or _now_iso(), _now_iso(), n))


def sync_push(rows, batch=None, app_log=None):
    """رفع تعديلات التطبيق. كله في معاملة واحدة (transaction) عشان مفيش نص شغل.

    حماية التعارض: كل صف ليه بصمة (hash) وقت آخر سحب. لو الصف اتغيّر على السيرفر
    بعد آخر سحب (يعني حد عدّله من الكمبيوتر)، الرفع بتاعه بيترفض، والسيرفر بيرجّع
    الصف الحالي في "conflicts" بدل ما يكتب فوق تعديل الكمبيوتر.
    """
    changed, mapping, conflicts, touched, removed = 0, {}, {}, [], []
    batch = str(batch or "").strip() or dt.datetime.now().strftime("b-%Y%m%d-%H%M%S")
    ts = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    log_rows = []
    state = _load_state()
    con = _con()
    try:
        con.execute("BEGIN IMMEDIATE")
        # سجلات التطبيق اللي جاية مع الرفع (الخانات اللي اتملت من الكمبيوتر على التليفون)
        for r in (app_log or []):
            if not isinstance(r, dict):
                continue
            log_rows.append({
                "ts": ts, "batch": batch, "device": "app", "coll": r.get("coll") or "",
                "title": r.get("title") or "", "field": r.get("field") or "",
                "old": r.get("old") or "", "new": r.get("new") or "",
                "direction": r.get("direction") or "down",
                "status": r.get("status") or "ok",
                "reason": r.get("reason") or "",
            })
        for coll, fields in SYNC_FIELDS.items():
            t = TABLE[coll]
            by_key = {}
            for r in con.execute("select * from %s" % t):
                d = dict(r)
                # بنفهرس بالمفتاح الطبيعي الصفوف اللي مفتاحها كامل بس.
                # الصفوف اللي مفتاحها فاضي (مثلًا قائمة انتظار من غير قرية/حي/تاريخ)
                # مبتدخلش الفهرس، عشان صفين فاضيين متطابقين مايتدمجوش في صف واحد.
                if _has_nkey(coll, d):
                    by_key.setdefault(_nkey(coll, d), d["id"])
            for row in (rows.get(coll) or []):
                try:
                    n = int(row.get("n") or 0)
                except (TypeError, ValueError):
                    continue
                if n <= 0:
                    continue
                if row.get("deleted"):
                    cur = _current_row(coll, n)
                    if cur is None or int(cur.get("deleted") or 0):
                        continue                       # متمسوح خلاص أو مش موجود هنا
                    del_at = str(row.get("deleted_at") or "").strip()
                    srv_upd = str(cur.get("updated_at") or "").strip()
                    if del_at and srv_upd and srv_upd > del_at:
                        # الطرف التاني عدّل الصف بعد الحذف: التعديل يكسب والحذف يتلغى
                        conflicts.setdefault(coll, {})[str(n)] = cur
                        log_rows.append({
                            "ts": ts, "batch": batch, "device": "app", "coll": coll,
                            "title": row_title(coll, cur), "field": "", "old": "", "new": "",
                            "direction": "up", "status": "ok",
                            "reason": "أُلغي الحذف — الطرف التاني عدّل الصف بعد الحذف",
                        })
                        continue
                    _delete(con, coll, n, when=del_at or None)
                    touched.append((coll, n))
                    log_rows.append({
                        "ts": ts, "batch": batch, "device": "app", "coll": coll,
                        "title": row_title(coll, cur), "field": "", "old": "", "new": "",
                        "direction": "up", "status": "ok", "reason": "تم الحذف من التليفون",
                    })
                    changed += 1
                    continue
                doc = {f: row[f] for f in fields if f in row}
                ph_ft = row.get("ftimes")
                if isinstance(ph_ft, str):        # ممكن تيجي نص JSON من التطبيق
                    try:
                        ph_ft = json.loads(ph_ft)
                    except (TypeError, ValueError):
                        ph_ft = {}
                if not isinstance(ph_ft, dict):
                    ph_ft = {}
                if row.get("items") is not None and coll in (PUR, ISS):
                    doc["items"] = row.get("items")
                if row.get("new"):
                    # الدمج بالمفتاح الطبيعي بشرط إن المفتاح كامل.
                    # لو المفتاح فاضي (مثلًا صف قائمة انتظار من غير قرية ولا حي ولا تاريخ)
                    # مفيش دمج خالص: الصف بيتضاف بمعرّف جديد، لأن مفيش حاجة تميّزه عن غيره.
                    key = _nkey(coll, row) if _has_nkey(coll, row) else None
                    if key is not None:
                        same = by_key.get(key)
                    else:
                        # مفتاح فاضي: مفيش دمج بالمفتاح خالص. بنطابق برقم الصف نفسه
                        # (المعرّف الفريد) بدل ما ندمج في صف عشوائي، ولو الرقم مش
                        # موجود على السيرفر يبقى صف جديد فعلًا.
                        same = n if _same_record(coll, _current_row(coll, n), doc) else None
                    if same is not None:
                        before = _current_row(coll, same)
                        _upsert(con, coll, same, doc)
                        mapping.setdefault(coll, {})[str(n)] = same
                        touched.append((coll, same))
                        log_rows.extend(_changed_row_log(coll, before, _current_row(coll, same) or doc,
                                                         fields, ts, batch))
                    else:
                        fresh = _next_id(con, t)
                        _upsert(con, coll, fresh, doc, force_new=True)
                        if key is not None:
                            by_key[key] = fresh
                        mapping.setdefault(coll, {})[str(n)] = fresh
                        touched.append((coll, fresh))
                        log_rows.extend(_new_row_log(coll, _current_row(coll, fresh) or doc, fields, ts, batch))
                else:
                    cur = _current_row(coll, n)
                    # ممكن الرقم نفسه يكون بيشير لبئر مختلف على السيرفر (ترقيم متفرّع).
                    # لو المفتاح الطبيعي مختلف، الرقم مش دليل: بندور بالمفتاح الطبيعي.
                    if cur is not None and _has_nkey(coll, row) and _nkey(coll, cur) != _nkey(coll, row):
                        same = by_key.get(_nkey(coll, row))
                        if same is not None and same != n:
                            n = same
                            cur = _current_row(coll, n)
                            mapping.setdefault(coll, {})[str(row.get("n"))] = n
                        else:
                            cur = None
                    # ترقيم الصف على التليفون مش لازم يساوي ترقيم السيرفر:
                    # لو الرقم مش موجود هنا بندور على الصف بمفتاحه الطبيعي (رقم البئر مثلًا)
                    # بدل ما نعمل صف مكرر أو نكتب فوق صف تاني.
                    if cur is None and _has_nkey(coll, row):
                        same = by_key.get(_nkey(coll, row))
                        if same is not None:
                            n = same
                            cur = _current_row(coll, n)
                            mapping.setdefault(coll, {})[str(row.get("n"))] = n
                    if cur is None:
                        # مفيش صف بالرقم ولا بالمفتاح: يبقى صف جديد فعلًا
                        fresh = _next_id(con, t)
                        _upsert(con, coll, fresh, doc, force_new=True, ftimes=ph_ft, stamp_now=False)
                        if _has_nkey(coll, row):
                            by_key[_nkey(coll, row)] = fresh
                        mapping.setdefault(coll, {})[str(row.get("n"))] = fresh
                        touched.append((coll, fresh))
                        log_rows.extend(_new_row_log(coll, _current_row(coll, fresh) or doc, fields, ts, batch))
                        changed += 1
                        continue
                    # الصف متمسوح على الكمبيوتر؟ التعديل الجاي من التليفون بيكسب لو أحدث من الحذف
                    if cur is not None and int(cur.get("deleted") or 0):
                        srv_del = str(cur.get("deleted_at") or "").strip()
                        ph_upd = str(row.get("updated_at") or "").strip()
                        if ph_upd and srv_del and ph_upd > srv_del:
                            con.execute("update %s set deleted=0, deleted_at=NULL, updated_at=? where id=?" % t,
                                        (_now_iso(), n))
                            cur = _current_row(coll, n)
                            log_rows.append({
                                "ts": ts, "batch": batch, "device": "app", "coll": coll,
                                "title": row_title(coll, cur or doc), "field": "", "old": "", "new": "",
                                "direction": "up", "status": "ok",
                                "reason": "أُلغي الحذف — التعديل على التليفون أحدث من الحذف",
                            })
                        else:
                            log_rows.append({
                                "ts": ts, "batch": batch, "device": "app", "coll": coll,
                                "title": row_title(coll, cur), "field": "", "old": "", "new": "",
                                "direction": "up", "status": "rejected",
                                "reason": "اتمسح على الكمبيوتر — هيتمسح من التليفون في المزامنة الجاية",
                            })
                            continue
                    prev = (state.get(coll) or {}).get(str(n))
                    if cur is not None and prev is not None and _row_hash(coll, cur) != prev:
                        conflicts.setdefault(coll, {})[str(n)] = cur
                        log_rows.append({
                            "ts": ts, "batch": batch, "device": "app", "coll": coll,
                            "title": row_title(coll, cur), "field": "", "old": "", "new": "",
                            "direction": "up", "status": "rejected",
                            "reason": "تعارض — عُدِّل على الكمبيوتر بعد آخر مزامنة.",
                        })
                        continue
                    # المسح بقى تعديل زي أي تعديل: القيمة الفاضية الجاية من التليفون
                    # بتتقبل لو معاها وقت أحدث من وقت الخانة على الكمبيوتر.
                    # لو مفيش وقت أحدث (جهاز قديم أو جهاز مالهوش قيمة) بنرفضها،
                    # فمفيش مسح بيحصل بالغلط.
                    if cur:
                        srv_ft0 = _ft_load(cur)
                        for f in list(doc.keys()):
                            nv, ov = doc.get(f), cur.get(f)
                            blank_new = nv is None or str(nv).strip() == ""
                            blank_old = ov is None or str(ov).strip() == ""
                            if not (blank_new and not blank_old):
                                continue
                            s_t = str(srv_ft0.get(f) or "").strip()
                            p_t = str(ph_ft.get(f) or "").strip()
                            real_s = bool(s_t) and s_t != SEED_FTIME
                            real_p = bool(p_t) and p_t != SEED_FTIME
                            if real_p and (not real_s or p_t > s_t):
                                log_rows.append({
                                    "ts": ts, "batch": batch, "device": "app", "coll": coll,
                                    "title": row_title(coll, cur), "field": f,
                                    "old": str(ov), "new": "",
                                    "direction": "up", "status": "ok",
                                    "reason": "مسح من التليفون — " + p_t,
                                })
                                continue
                            del doc[f]
                            log_rows.append({
                                "ts": ts, "batch": batch, "device": "app", "coll": coll,
                                "title": row_title(coll, cur), "field": f,
                                "old": str(ov), "new": "",
                                "direction": "up", "status": "rejected",
                                "reason": "مرفوض — مفيش وقت أحدث للمسح",
                            })
                    # مقارنة على مستوى الخانة: الخانة الأحدث وقتًا هي اللي تكسب
                    if cur:
                        srv_ft = _ft_load(cur)
                        for f in list(doc.keys()):
                            s_t = str(srv_ft.get(f) or "").strip()
                            p_t = str(ph_ft.get(f) or "").strip()
                            # وقت البذرة (أو الفاضي) مش دليل: بنرجع للقاعدة القديمة
                            # (قيمة التليفون تفضل) لما مفيش وقت حقيقي على الطرفين.
                            real_s = bool(s_t) and s_t != SEED_FTIME
                            real_p = bool(p_t) and p_t != SEED_FTIME
                            if not (real_s and (not real_p or s_t > p_t)):
                                continue
                            if _same_val(cur.get(f), doc.get(f)):
                                del doc[f]
                                continue
                            # ممنوع الفاضي على الكمبيوتر يمسح قيمة موجودة على التليفون
                            if not str(cur.get(f) or "").strip() and str(doc.get(f) or "").strip():
                                continue
                            log_rows.append({
                                "ts": ts, "batch": batch, "device": "app", "coll": coll,
                                "title": row_title(coll, cur), "field": f,
                                "old": "" if doc.get(f) is None else str(doc.get(f)),
                                "new": "" if cur.get(f) is None else str(cur.get(f)),
                                "direction": "up", "status": "ok",
                                "reason": "أحدث على الكمبيوتر — كمبيوتر %s / تليفون %s" % (s_t, p_t),
                            })
                            del doc[f]
                            _rej = dict(cur)
                            _rej["_rejected"] = sorted(set((conflicts.get(coll, {}).get(str(n)) or {}).get("_rejected", []) + [f]))
                            conflicts.setdefault(coll, {})[str(n)] = _rej
                        if not doc:
                            continue

                    # سجل الفروق خانة خانة قبل الكتابة (إلا لو الصف صامت: التطبيق سجّله بالفعل)
                    if cur and not row.get("silent"):
                        for f in fields:
                            if f not in doc:
                                continue
                            if _same_val(cur.get(f), doc.get(f)):
                                continue
                            log_rows.append({
                                "ts": ts, "batch": batch, "device": "app", "coll": coll,
                                "title": row_title(coll, cur), "field": f,
                                "old": "" if cur.get(f) is None else str(cur.get(f)),
                                "new": "" if doc.get(f) is None else str(doc.get(f)),
                                "direction": "up", "status": "ok", "reason": "",
                            })
                    _upsert(con, coll, n, doc, ftimes=ph_ft, stamp_now=False)
                    if _has_nkey(coll, row):
                        by_key.setdefault(_nkey(coll, row), n)
                    touched.append((coll, n))
                changed += 1
        _log_insert(con, log_rows)
        con.commit()
    except Exception:
        con.rollback()
        raise
    finally:
        con.close()

    # تحديث بصمات الصفوف اللي اتكتبت، ومسح بصمات المحذوف
    for coll, n in touched:
        cur = _current_row(coll, n)
        if cur is not None:
            state.setdefault(coll, {})[str(n)] = _row_hash(coll, cur)
    for coll, n in removed:
        state.get(coll, {}).pop(str(n), None)
    _save_state(state)

    return {"ok": True, "changed": changed, "map": mapping, "conflicts": conflicts,
            "batch": batch, "log": log_batch(batch)}
