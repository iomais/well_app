# -*- coding: utf-8 -*-
# ==========================================================================
# ملف قديم (legacy) — مش مستخدم في التطبيق خالص.
# ده مسار Firestore اللي كان شغال قبل ما الموقع يبقى محلي على SQLite.
# التطبيق بقى بيستخدم store_sqlite.py بس (app.py / inventory.py / waitlist.py
# كلهم بيعملوا import store_sqlite). متستدعيهوش من أي كود شغال: محتاج
# google-cloud-firestore ومفاتيح Firebase، وده اتشال خلاص.
# سايبناه هنا للمرجع بس (تاريخ طبقة البيانات القديمة).
# ==========================================================================
"""طبقة البيانات: كل القراءة والكتابة على Firestore في مكان واحد.

الموقع بيشوف كل صف بالشكل القديم نفسه (id رقمي ثابت + الأعمدة)، والـ id الرقمي
ده بيتخزن جوه المستند في حقل n. مفتاح المستند نفسه (uid) نصي وثابت، وهو اللي
التطبيق بيستخدمه في المزامنة.
"""
import datetime as dt
import os
import time

from google.api_core import exceptions as gexc
from google.cloud import firestore

WELLS, WAIT, INV, PUR, ISS = "wells", "waitlist", "inventory", "purchases", "issues"
COLLECTIONS = [WELLS, WAIT, INV, PUR, ISS]

_db = None


def db():
    global _db
    if _db is None:
        project = os.environ.get("FIREBASE_PROJECT", "wells-app-b1a42")
        _db = firestore.Client(project=project, database="(default)")
    return _db


def _now():
    return dt.datetime.now(dt.timezone.utc)


RETRYABLE = (gexc.PermissionDenied, gexc.ServiceUnavailable, gexc.Aborted,
             gexc.InternalServerError, gexc.DeadlineExceeded)


def _retry(fn, tries=5):
    """فايربيز بيرجّع 403 متقطع أحياناً مع أول دقايق بعد ضبط الصلاحيات، فالكتابة بتتعاد."""
    last = None
    for i in range(tries):
        try:
            return fn()
        except RETRYABLE as e:
            last = e
            time.sleep(0.4 * (i + 1))
    raise last


def _docs(coll):
    """كل مستندات مجموعة (المحذوفة كمان، اللي بيقرر يستبعدها هو اللي بينده)."""
    return [{"uid": d.id, **(d.to_dict() or {})} for d in db().collection(coll).stream()]


def _live(coll):
    return [d for d in _docs(coll) if not d.get("deleted")]


def _n(doc, default=0):
    try:
        return int(doc.get("n") or default)
    except (TypeError, ValueError):
        return default


def _next_n(coll):
    return max([_n(d) for d in _docs(coll)] or [0]) + 1


def _find(coll, n):
    """يجيب مستند بالرقم الرقمي اللي الموقع شايفه."""
    for d in _live(coll):
        if _n(d) == int(n):
            return d
    return None


def _uid(coll, n):
    d = _find(coll, n)
    return d["uid"] if d else None


def find_any(coll, n):
    """زي _find بس بيشوف المحذوف كمان (للتراجع عن الحذف)."""
    for d in _docs(coll):
        if _n(d) == int(n):
            return d
    return None


def _clean_out(d):
    d = dict(d)
    d["id"] = _n(d)
    d.pop("n", None)
    d.pop("updated_at", None)
    return d


# ===================== الآبار =====================

def wells():
    rows = sorted(_live(WELLS), key=lambda d: (_n(d), d["uid"]))
    return [_clean_out(r) for r in rows]


def well(uid):
    snap = db().collection(WELLS).document(uid).get()
    return _clean_out({"uid": snap.id, **(snap.to_dict() or {})}) if snap.exists else None


def add_well(vals, uid=None, n=None):
    """يضيف بئر. لو uid متبعت (تراجع عن حذف) بيرجّعه بنفس مفتاحه ورقمه."""
    if uid:
        old = db().collection(WELLS).document(uid).get()
        old = old.to_dict() if old.exists else {}
        n = n or old.get("n") or _next_n(WELLS)
    else:
        n = n or _next_n(WELLS)
        uid = "well-%d-%s" % (n, dt.datetime.now().strftime("%H%M%S%f")[:10])
    doc = {**vals, "n": int(n), "legacy_id": int(n), "deleted": False, "updated_at": _now()}
    _retry(lambda: db().collection(WELLS).document(uid).set(doc))
    return well(uid)


def save_well(uid, vals):
    _retry(lambda: db().collection(WELLS).document(uid).set(
        {**vals, "deleted": False, "updated_at": _now()}, merge=True))
    return well(uid)


def delete_well(uid):
    _retry(lambda: db().collection(WELLS).document(uid).set({"deleted": True, "updated_at": _now()}, merge=True))


def well_index():
    """n -> (uid, well_name, well_no, village, area, imam) للربط في الانتظار والصرف."""
    return {_n(d): d for d in _live(WELLS)}


# ===================== قائمة الانتظار =====================

def waitlist():
    wells_by_n = well_index()
    rows = _live(WAIT)
    rows.sort(key=lambda d: (d.get("converted_at") is not None,
                             d.get("priority") is None,
                             d.get("priority") if d.get("priority") is not None else 0,
                             _n(d)))
    out = []
    for r in rows:
        d = _clean_out(r)
        w = wells_by_n.get(d.get("well_id"))
        d["well_name"] = w.get("well_name") if w else None
        d["well_no"] = w.get("well_no") if w else None
        out.append(d)
    return out


def wait(uid):
    snap = db().collection(WAIT).document(uid).get()
    return _clean_out({"uid": snap.id, **(snap.to_dict() or {})}) if snap.exists else None


def wait_by_id(n):
    d = _find(WAIT, n)
    return _clean_out(d) if d else None


def add_wait(rec):
    n = _next_n(WAIT)
    uid = "wait-%d" % n
    _retry(lambda: db().collection(WAIT).document(uid).set(
        {**rec, "n": n, "legacy_id": n, "deleted": False, "updated_at": _now()}))
    return n


def wait_convert(n, well_n):
    d = _find(WAIT, n)
    if not d or d.get("converted_at"):
        return False
    w = _find(WELLS, well_n)
    if not w:
        return False
    _retry(lambda: db().collection(WAIT).document(d["uid"]).set(
        {"well_id": int(well_n), "well_uid": w["uid"],
         "converted_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
         "updated_at": _now()}, merge=True))
    return True


def wait_unconvert(n):
    d = _find(WAIT, n)
    if not d:
        return False
    _retry(lambda: db().collection(WAIT).document(d["uid"]).set(
        {"well_id": None, "well_uid": None, "converted_at": None, "updated_at": _now()}, merge=True))
    return True


# ===================== المخزن =====================

def items():
    return [_clean_out(d) for d in sorted(_live(INV), key=lambda d: _n(d))]


def set_price(n, price):
    d = _find(INV, n)
    if not d:
        return False
    _retry(lambda: db().collection(INV).document(d["uid"]).set({"price": price, "updated_at": _now()}, merge=True))
    return True


def purchase(kind, supplier, note, wells_count=0, lines=None):
    """تسجيل مشتريات: إما أطقم كاملة (wells_count) أو أصناف ناقصة (lines={n: qty}).
    بيرجع (id, total) أو (None, رسالة خطأ)."""
    coll = db().collection(INV)
    refs = [coll.document(d["uid"]) for d in _live(INV)]
    tx = db().transaction()

    @firestore.transactional
    def run(transaction):
        snaps = list(transaction.get_all(refs))
        by_n = {_n(s.to_dict() or {}, 0): s for s in snaps}
        bought, total = [], 0.0
        if kind == "partial":
            for n, qty in (lines or {}).items():
                s = by_n.get(int(n))
                if not s:
                    continue
                it = s.to_dict()
                cost = round(float(qty) * float(it.get("price") or 0), 6)
                bought.append((int(n), s.id, it, float(qty), cost))
                total += cost
            if not bought:
                return None, "أدخل كمية لصنف واحد على الأقل."
        else:
            for n, s in by_n.items():
                it = s.to_dict()
                added = round(float(it.get("qty_per_well") or 0) * wells_count, 6)
                cost = round(added * float(it.get("price") or 0), 6)
                bought.append((n, s.id, it, added, cost))
                total += added * float(it.get("price") or 0)
        pn = _next_n(PUR)
        pid = "purch-%d" % pn
        doc = {"n": pn, "legacy_id": pn, "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
               "kind": kind, "wells_count": wells_count, "supplier": supplier, "note": note,
               "total_cost": total, "deleted": False, "updated_at": _now(),
               "items": [{"item_id": n, "item_uid": uid, "name_ar": it.get("name_ar"),
                          "unit": it.get("unit"), "qty": qty, "cost": cost}
                         for n, uid, it, qty, cost in bought]}
        transaction.set(db().collection(PUR).document(pid), doc)
        for n, uid, it, qty, cost in bought:
            transaction.set(coll.document(uid),
                            {"stock": round(float(it.get("stock") or 0) + qty, 6),
                             "updated_at": _now()}, merge=True)
        return pid, total

    return _retry(lambda: run(tx))


def issue(well_n, contractor, lines):
    """صرف خامات لبئر: lines=[{id, qty, source}]. بيرجع (id, org_cost) أو (None, رسالة)."""
    coll = db().collection(INV)
    refs = [coll.document(d["uid"]) for d in _live(INV)]
    tx = db().transaction()

    @firestore.transactional
    def run(transaction):
        w = _find(WELLS, well_n)
        if not w:
            return None, "اختر بئراً من القائمة أولاً."
        snaps = list(transaction.get_all(refs))
        by_n = {_n(s.to_dict() or {}, 0): s for s in snaps}
        out, org_cost = [], 0.0
        for ln in lines:
            s = by_n.get(int(ln["id"]))
            if not s:
                continue
            it = s.to_dict()
            qty = float(ln["qty"])
            src = ln["source"]
            if src == "من المخزن":
                if float(it.get("stock") or 0) + 1e-9 < qty:
                    return None, ("الرصيد غير كافٍ للصنف: %s (المتاح: %s | المطلوب: %s)"
                                  % (it.get("name_ar"), it.get("stock"), qty))
                cost = round(qty * float(it.get("price") or 0), 6)
            else:
                cost = 0.0
            org_cost += cost
            out.append((int(ln["id"]), s.id, it, qty, src, cost))
        if not out:
            return None, "أدخل كمية لصنف واحد على الأقل."
        inn = _next_n(ISS)
        iid = "issue-%d" % inn
        doc = {"n": inn, "legacy_id": inn, "well_id": int(well_n), "well_uid": w["uid"],
               "well_no": w.get("well_no"), "well_name": w.get("well_name"),
               "contractor": contractor, "date": dt.datetime.now().strftime("%Y-%m-%d %H:%M"),
               "org_cost": org_cost, "deleted": False, "updated_at": _now(),
               "items": [{"item_id": n, "item_uid": uid, "name_ar": it.get("name_ar"),
                          "name_en": it.get("name_en"), "unit": it.get("unit"), "qty": qty,
                          "source": src, "cost": cost}
                         for n, uid, it, qty, src, cost in out]}
        transaction.set(db().collection(ISS).document(iid), doc)
        for n, uid, it, qty, src, cost in out:
            if src == "من المخزن":
                left = round(float(it.get("stock") or 0) - qty, 6)
                transaction.set(coll.document(uid),
                                {"stock": 0 if abs(left) < 1e-9 else left, "updated_at": _now()},
                                merge=True)
        return iid, org_cost

    return _retry(lambda: run(tx))


def purchases():
    rows = sorted(_live(PUR), key=lambda d: _n(d), reverse=True)
    return [_clean_out(r) for r in rows]


def issues():
    rows = sorted(_live(ISS), key=lambda d: _n(d))
    return [_clean_out(r) for r in rows]


# ===================== النسخ الاحتياطي =====================

def dump():
    """نفس شكل النسخة الاحتياطية القديمة بالظبط."""
    return {
        "wells": [_clean_out(d) for d in sorted(_live(WELLS), key=_n)],
        "waitlist": [_clean_out(d) for d in sorted(_live(WAIT), key=_n)],
        "inventory": [_clean_out(d) for d in sorted(_live(INV), key=_n)],
        "purchases": [_clean_out(d) for d in sorted(_live(PUR), key=_n)],
        "issues": [_clean_out(d) for d in sorted(_live(ISS), key=_n)],
    }


def counts():
    return {c: len(_live(c)) for c in COLLECTIONS}


def restore(data):
    """يستبدل كل الداتا. بياخد نفس شكل النسخة الاحتياطية."""
    batch = db().batch()
    for coll in COLLECTIONS:
        for d in _docs(coll):
            batch.delete(db().collection(coll).document(d["uid"]))
    _retry(batch.commit)
    plan = [(WELLS, "well", data.get("wells") or []),
            (WAIT, "wait", data.get("waitlist") or []),
            (INV, "item", data.get("inventory") or []),
            (PUR, "purch", data.get("purchases") or []),
            (ISS, "issue", data.get("issues") or [])]
    for coll, prefix, rows in plan:
        for r in rows:
            r = dict(r)
            n = int(r.get("id") or r.get("n") or 0)
            if n <= 0:
                n = _next_n(coll)
            uid = r.get("uid") or "%s-%d" % (prefix, n)
            doc = {k: v for k, v in r.items() if k not in ("id", "uid")}
            doc.update({"n": n, "legacy_id": n, "deleted": False, "updated_at": _now()})
            _retry(lambda: db().collection(coll).document(uid).set(doc))
    return counts()


# ===================== المزامنة مع تطبيق الأندرويد =====================
# التطبيق بيدفع اللي اتغيّر محلياً وبيسحب الباقي. كل صف بيتعرف برقمه n،
# والحذف ناعم (deleted=true) عشان الأجهزة التانية تعرف تمسحه.

SYNC_FIELDS = {
    WELLS: ["imam", "village", "area", "well_name", "well_no", "imam_phone", "location",
            "cycle", "start_date", "open_date", "depth", "last_visit", "deputy_phone",
            "mayor_phone", "notes"],
    WAIT: ["village", "area", "visit_date", "visited_by", "guide_name", "guide_phone",
           "priority", "notes", "well_id", "converted_at"],
    INV: ["name_ar", "name_en", "unit", "qty_per_well", "price", "stock"],
    PUR: ["date", "kind", "wells_count", "supplier", "note", "total_cost", "items"],
    ISS: ["well_id", "contractor", "date", "org_cost", "items"],
}
SYNC_PREFIX = {WELLS: "well", WAIT: "wait", INV: "item", PUR: "purch", ISS: "issue"}


def sync_pull():
    """كل الصفوف بشكل التطبيق بيفهمه (n + الأعمدة بس)."""
    out = {}
    for coll, fields in SYNC_FIELDS.items():
        rows = []
        for d in _docs(coll):
            row = {"n": _n(d)}
            for f in fields:
                if f in d:
                    row[f] = d[f]
            if d.get("deleted"):
                row["deleted"] = True
            rows.append(row)
        out[coll] = rows
    return out


# المفتاح الطبيعي لكل مجموعة: بيمنع التكرار لو التطبيق قال "new" لصف موجود أصلاً
NATURAL_KEY = {
    WELLS: ("well_no", "village", "well_name"),
    WAIT: ("village", "area", "guide_name", "visit_date"),
    INV: ("name_ar", "name_en"),
    PUR: ("date", "supplier", "note"),
    ISS: ("well_id", "date", "contractor"),
}


def _nkey(coll, row):
    return tuple(str(row.get(f) or "").strip() for f in NATURAL_KEY.get(coll, ()))


def sync_push(rows):
    """بيرفع صفوف التطبيق. الصف الجديد (new) بياخد رقم جديد من السيرفر
    وبيرجع في الخريطة عشان التطبيق يظبط رقمه المحلي.
    لو الصف الجديد مطابق لصف موجود بالفعل (نفس المفتاح الطبيعي) بنستخدم
    الصف الموجود بدل ما نعمل نسخة تانية — ده اللي بيمنع التكرار في أول مزامنة."""
    changed, mapping = 0, {}
    for coll, fields in SYNC_FIELDS.items():
        by_key = {}
        for d in _live(coll):
            by_key.setdefault(_nkey(coll, d), d)
        for r in (rows.get(coll) or []):
            try:
                n = int(r.get("n") or 0)
            except (TypeError, ValueError):
                continue
            if n <= 0:
                continue
            doc = {f: r[f] for f in fields if f in r}
            doc["updated_at"] = _now()
            doc["deleted"] = bool(r.get("deleted", False))
            if r.get("new"):
                same = by_key.get(_nkey(coll, r))
                if same is not None:
                    # موجود بالفعل: نربط رقم التطبيق برقمه، ونحدّثه بالجديد بس
                    n = _n(same)
                    uid = same["uid"]
                    mapping.setdefault(coll, {})[str(r.get("n"))] = n
                else:
                    n = _next_n(coll)
                    uid = "%s-%d" % (SYNC_PREFIX[coll], n)
                    mapping.setdefault(coll, {})[str(r.get("n"))] = n
                    by_key[_nkey(coll, r)] = {"uid": uid, "n": n, **doc}
            else:
                d = find_any(coll, n)
                uid = d["uid"] if d else "%s-%d" % (SYNC_PREFIX[coll], n)
            doc.update({"n": n, "legacy_id": n})
            _retry(lambda: db().collection(coll).document(uid).set(doc, merge=True))
            changed += 1
    return {"ok": True, "changed": changed, "map": mapping}
