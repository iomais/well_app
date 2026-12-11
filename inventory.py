# -*- coding: utf-8 -*-
"""مخزن خامات الآبار: نفس منطق سكربت سطح المكتب، بس البيانات في Firestore."""
import math
import re

from flask import Blueprint, jsonify, render_template, request

import os

# نفس اختيار طبقة البيانات اللي في app.py: SQLite محلي افتراضيًا،
# وفايربيز بس لو WELLS_BACKEND=firestore.
if os.environ.get("WELLS_BACKEND", "sqlite").strip().lower() == "firestore":
    import store  # noqa: E402
else:
    import store_sqlite as store  # noqa: E402

bp = Blueprint("inventory", __name__)

SRC_STORE = "من المخزن"
SRC_VILLAGE = "مساهمة أهل القرية"
UNDEFINED = "غير محدد"
PK_FULL, PK_PARTIAL = "full", "partial"

# (الاسم العربي، الإنجليزي، الوحدة، الكمية لكل بئر، السعر)
DEFAULT_ITEMS = [
    ("مضخة مياه", "Pump (1.5 HP)", "قطعة", 1, 400000),
    ("كابل المضخة", "Pump Wire", "متر", 150, 4500),
    ("ماسورة بولي", "Polle Pipe", "لفة", 1, 200000),
    ("حبل تثبيت", "Kamba", "قطعة", 2, 70000),
    ("طقم لحام كابل", "Joint Kit", "قطعة", 1, 50000),
    ("أفيز بلاستيك", "Cable Tie", "باكيت", 1, 15000),
    ("كوع تجميع", "Elbo Complin", "قطعة", 3, 5000),
    ("جلبة مسلوبة", "R/Socket", "قطعة", 1, 10000),
    ("أدابتور مسلوب", "R/Adaptor", "قطعة", 1, 15000),
    ("خزان مياه (5000 لتر)", "Water Tank (5000L)", "قطعة", 1, 0),
]


def init_inv():
    """أول تشغيل: نزرع الأصناف الافتراضية لو المخزن فاضي."""
    if store.counts()["inventory"]:
        return
    for i, (a, e, u, q, p) in enumerate(DEFAULT_ITEMS, 1):
        store.db().collection(store.INV).document("item-%d" % i).set(
            {"n": i, "legacy_id": i, "name_ar": a, "name_en": e, "unit": u,
             "qty_per_well": q, "price": p, "stock": 0, "deleted": False,
             "updated_at": store._now()})


def num(v):
    """رقم صالح غير سالب أو None."""
    if isinstance(v, bool):
        return None
    if isinstance(v, str):
        s = v.translate(str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789"))
        for ch in ("\u200f", "\u200e", " ", "\u00a0", "٬", ","):
            s = s.replace(ch, "")
        s = s.replace("٫", ".").replace("،", ".")
        if not re.match(r"^(\d+(\.\d*)?|\.\d+)$", s):
            return None
        v = s
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    if math.isnan(f) or math.isinf(f) or f < 0:
        return None
    return f


def store_num(v):
    v = round(float(v), 6)
    return int(v) if v == int(v) else v


def possible(it):
    q = it["qty_per_well"]
    return 0 if q <= 0 else int(math.floor(it["stock"] / q + 1e-9))


@bp.get("/inventory")
def page():
    return render_template("inventory.html")


@bp.get("/api/inv")
def state():
    items = []
    for d in store.items():
        d["enough"] = possible(d)
        items.append(d)
    wells = [{"id": w["id"], "well_no": w.get("well_no"), "well_name": w.get("well_name"),
              "village": w.get("village"), "area": w.get("area"), "imam": w.get("imam")}
             for w in store.wells()]
    n = min((possible(i) for i in items), default=0)
    return jsonify(items=items, enough_all=n, purchases=store.purchases(),
                   wells=wells, issues=store.issues())


def err(msg, code=400):
    return jsonify(error=msg), code


@bp.post("/api/inv/price")
def set_price():
    d = request.get_json(force=True) or {}
    price = num(d.get("price"))
    if price is None:
        return err("أدخل رقماً صحيحاً للسعر.")
    if not store.set_price(d.get("id"), store_num(price)):
        return err("الصنف غير موجود.", 404)
    return jsonify(ok=True)


@bp.post("/api/inv/purchase")
def purchase():
    d = request.get_json(force=True) or {}
    partial = d.get("mode") == PK_PARTIAL
    supplier = str(d.get("supplier") or "").strip() or UNDEFINED
    note = str(d.get("note") or "").strip()
    items = {it["id"]: it for it in store.items()}
    lines, count = {}, 0
    if partial:
        q = d.get("items") or {}
        for n, it in items.items():
            raw = q.get(str(n), "")
            qty = 0.0 if raw in ("", None) else num(raw)
            if qty is None:
                return err("الكمية غير صحيحة للصنف: " + it["name_ar"])
            if qty > 0:
                lines[int(n)] = store_num(qty)
        if not lines:
            return err("أدخل كمية لصنف واحد على الأقل.")
    else:
        cnt = num(d.get("count"))
        if cnt is None or cnt < 1 or cnt != int(cnt):
            return err("أدخل عدداً صحيحاً للآبار (1 أو أكثر).")
        count = int(cnt)
    pid, total = store.purchase(PK_PARTIAL if partial else PK_FULL, supplier, note,
                                wells_count=count, lines=lines)
    if pid is None:
        return err(total)
    return jsonify(ok=True, id=pid, total_cost=store_num(total))


@bp.post("/api/inv/issue")
def issue():
    d = request.get_json(force=True) or {}
    contractor = str(d.get("contractor") or "").strip() or UNDEFINED
    items = {it["id"]: it for it in store.items()}
    lines = []
    for ln in d.get("lines") or []:
        try:
            n = int(ln.get("id"))
        except (TypeError, ValueError):
            continue
        it = items.get(n)
        if not it:
            continue
        qty = num(ln.get("qty", 0))
        src = ln.get("source")
        if qty is None or src not in (SRC_STORE, SRC_VILLAGE):
            return err("الكمية غير صحيحة للصنف: " + it["name_ar"])
        if src == SRC_STORE and it["stock"] + 1e-9 < qty:
            return err("الرصيد غير كافٍ للصنف: %s (المتاح: %s | المطلوب: %s)"
                       % (it["name_ar"], store_num(it["stock"]), store_num(qty)))
        if qty > 0:
            lines.append({"id": n, "qty": qty, "source": src})
    if not lines:
        return err("أدخل كمية لصنف واحد على الأقل.")
    iid, org_cost = store.issue(d.get("well_id"), contractor, lines)
    if iid is None:
        return err(org_cost)
    return jsonify(ok=True, id=iid, org_cost=store_num(org_cost))
