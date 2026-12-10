# -*- coding: utf-8 -*-
"""مخزن خامات الآبار: نفس منطق سكربت سطح المكتب، بجداول inv_* داخل wells.db."""
import math
import re
import sqlite3
from datetime import datetime

from flask import Blueprint, current_app, jsonify, render_template, request

bp = Blueprint("inventory", __name__)

SRC_STORE = "من المخزن"
SRC_VILLAGE = "مساهمة أهل القرية"
UNDEFINED = "غير محدد"
PK_FULL, PK_PARTIAL = "full", "partial"
DATE_FMT = "%Y-%m-%d %H:%M"

# (الاسم العربي، الإنجليزي، الوحدة، الكمية لكل بئر، السعر)
DEFAULT_ITEMS = [
    ("مضخة مياه", "Pump (1.5 HP)", "قطعة", 1, 400000),
    ("كابل المضخة", "Pump Wire", "متر", 150, 4500),
    ("ماسورة بولي", "Polle Pipe", "لفة", 1, 200000),
    ("حبل تثبيت", "Kamba", "قطعة", 2, 70000),
    ("طقم لحام كابل", "Joint Kit", "قطعة", 1, 50000),
    ("أفيز بلاستيك", "Cable Tie", "باكيت", 1, 15000),
    ("كوع تجميع", "Elbo Complin", "قطعة", 3, 5000),
    ("جلبة مسلوبة", "R/ Socket", "قطعة", 1, 10000),
    ("أدابتور مسلوب", "R/ Adaptor", "قطعة", 1, 15000),
    ("خزان مياه (5000 لتر)", "Water Tank (5000L)", "قطعة", 1, 0),
]

SCHEMA = """
CREATE TABLE IF NOT EXISTS inv_items (
  id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL, name_en TEXT, unit TEXT,
  qty_per_well REAL NOT NULL, price REAL NOT NULL, stock REAL NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS inv_purchases (
  id INTEGER PRIMARY KEY AUTOINCREMENT, date TEXT, kind TEXT, wells_count INTEGER,
  supplier TEXT, note TEXT, total_cost REAL);
CREATE TABLE IF NOT EXISTS inv_purchase_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT, purchase_id INTEGER NOT NULL, item_id INTEGER,
  name_ar TEXT, unit TEXT, qty REAL, cost REAL);
CREATE TABLE IF NOT EXISTS inv_issues (
  id INTEGER PRIMARY KEY AUTOINCREMENT, well_id INTEGER NOT NULL, contractor TEXT,
  date TEXT, org_cost REAL);
CREATE TABLE IF NOT EXISTS inv_issue_items (
  id INTEGER PRIMARY KEY AUTOINCREMENT, issue_id INTEGER NOT NULL, item_id INTEGER,
  name_ar TEXT, name_en TEXT, unit TEXT, qty REAL, source TEXT, cost REAL);
"""


def init_inv(path):
    con = sqlite3.connect(path)
    con.executescript(SCHEMA)
    if con.execute("SELECT COUNT(*) FROM inv_items").fetchone()[0] == 0:
        for i, (a, e, u, q, p) in enumerate(DEFAULT_ITEMS, 1):
            con.execute("INSERT INTO inv_items (id,name_ar,name_en,unit,qty_per_well,price,stock) "
                        "VALUES (?,?,?,?,?,?,0)", (i, a, e, u, q, p))
    con.commit()
    con.close()


def conn():
    c = sqlite3.connect(current_app.config["DB"], timeout=10)
    c.row_factory = sqlite3.Row
    return c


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


def store(v):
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
    c = conn()
    items = []
    for r in c.execute("SELECT * FROM inv_items ORDER BY id"):
        d = dict(r)
        d["enough"] = possible(d)
        items.append(d)
    purchases = []
    for p in c.execute("SELECT * FROM inv_purchases ORDER BY id DESC"):
        d = dict(p)
        d["items"] = [dict(x) for x in c.execute(
            "SELECT * FROM inv_purchase_items WHERE purchase_id=? ORDER BY id", (p["id"],))]
        purchases.append(d)
    wells = [dict(w) for w in c.execute(
        "SELECT id, well_no, well_name, village, area, imam FROM wells ORDER BY id")]
    issues = []
    for i in c.execute("SELECT * FROM inv_issues ORDER BY id"):
        d = dict(i)
        d["items"] = [dict(x) for x in c.execute(
            "SELECT * FROM inv_issue_items WHERE issue_id=? ORDER BY item_id", (i["id"],))]
        issues.append(d)
    c.close()
    n = min((possible(i) for i in items), default=0)
    return jsonify(items=items, enough_all=n, purchases=purchases, wells=wells, issues=issues)


def err(msg, code=400):
    return jsonify(error=msg), code


@bp.post("/api/inv/price")
def set_price():
    d = request.get_json(force=True) or {}
    price = num(d.get("price"))
    if price is None:
        return err("أدخل رقماً صحيحاً للسعر.")
    c = conn()
    cur = c.execute("UPDATE inv_items SET price=? WHERE id=?", (store(price), d.get("id")))
    c.commit()
    c.close()
    if cur.rowcount != 1:
        return err("الصنف غير موجود.", 404)
    return jsonify(ok=True)


@bp.post("/api/inv/purchase")
def purchase():
    d = request.get_json(force=True) or {}
    partial = d.get("mode") == PK_PARTIAL
    supplier = str(d.get("supplier") or "").strip() or UNDEFINED
    note = str(d.get("note") or "").strip()
    c = conn()
    try:
        c.execute("BEGIN IMMEDIATE")
        items = [dict(r) for r in c.execute("SELECT * FROM inv_items ORDER BY id")]
        total, bought, count = 0.0, [], 0
        if partial:
            q = d.get("items") or {}
            for it in items:
                raw = q.get(str(it["id"]), "")
                qty = 0.0 if raw in ("", None) else num(raw)
                if qty is None:
                    c.rollback()
                    return err("الكمية غير صحيحة للصنف: " + it["name_ar"])
                if qty <= 0:
                    continue
                cost = round(qty * it["price"], 6)
                bought.append((it, qty, cost))
                total += cost
            if not bought:
                c.rollback()
                return err("أدخل كمية لصنف واحد على الأقل.")
        else:
            cnt = num(d.get("count"))
            if cnt is None or cnt < 1 or cnt != int(cnt):
                c.rollback()
                return err("أدخل عدداً صحيحاً للآبار (1 أو أكثر).")
            count = int(cnt)
            for it in items:
                added = round(it["qty_per_well"] * count, 6)
                bought.append((it, added, round(added * it["price"], 6)))
                total += added * it["price"]
        cur = c.execute(
            "INSERT INTO inv_purchases (date,kind,wells_count,supplier,note,total_cost) VALUES (?,?,?,?,?,?)",
            (datetime.now().strftime(DATE_FMT), PK_PARTIAL if partial else PK_FULL, count,
             supplier, note, store(total)))
        pid = cur.lastrowid
        for it, qty, cost in bought:
            c.execute("UPDATE inv_items SET stock=? WHERE id=?", (store(it["stock"] + qty), it["id"]))
            if partial:
                c.execute("INSERT INTO inv_purchase_items (purchase_id,item_id,name_ar,unit,qty,cost) "
                          "VALUES (?,?,?,?,?,?)", (pid, it["id"], it["name_ar"], it["unit"], store(qty), store(cost)))
        c.commit()
    except sqlite3.Error as e:
        c.rollback()
        return err("تعذّر الحفظ: " + str(e), 500)
    finally:
        c.close()
    return jsonify(ok=True, id=pid)


@bp.post("/api/inv/issue")
def issue():
    d = request.get_json(force=True) or {}
    contractor = str(d.get("contractor") or "").strip() or UNDEFINED
    c = conn()
    try:
        c.execute("BEGIN IMMEDIATE")
        well = c.execute("SELECT id FROM wells WHERE id=?", (d.get("well_id"),)).fetchone()
        if not well:
            c.rollback()
            return err("اختر بئراً من القائمة أولاً.")
        items = {r["id"]: dict(r) for r in c.execute("SELECT * FROM inv_items")}
        lines, org_cost = [], 0.0
        for ln in d.get("lines") or []:
            it = items.get(ln.get("id"))
            if not it:
                continue
            qty = num(ln.get("qty", 0))
            src = ln.get("source")
            if qty is None or src not in (SRC_STORE, SRC_VILLAGE):
                c.rollback()
                return err("الكمية غير صحيحة للصنف: " + it["name_ar"])
            if src == SRC_STORE:
                if it["stock"] + 1e-9 < qty:
                    c.rollback()
                    return err("الرصيد غير كافٍ للصنف: %s (المتاح: %s | المطلوب: %s)"
                               % (it["name_ar"], store(it["stock"]), store(qty)))
                cost = round(qty * it["price"], 6)
            else:
                cost = 0.0
            org_cost += cost
            lines.append((it, qty, src, cost))
        if not any(q > 0 for _, q, _, _ in lines):
            c.rollback()
            return err("أدخل كمية لصنف واحد على الأقل.")
        cur = c.execute("INSERT INTO inv_issues (well_id,contractor,date,org_cost) VALUES (?,?,?,?)",
                        (well["id"], contractor, datetime.now().strftime(DATE_FMT), store(org_cost)))
        iid = cur.lastrowid
        for it, qty, src, cost in lines:
            if qty <= 0:
                continue
            if src == SRC_STORE:
                left = round(it["stock"] - qty, 6)
                c.execute("UPDATE inv_items SET stock=? WHERE id=?",
                          (store(0 if abs(left) < 1e-9 else left), it["id"]))
            c.execute("INSERT INTO inv_issue_items (issue_id,item_id,name_ar,name_en,unit,qty,source,cost) "
                      "VALUES (?,?,?,?,?,?,?,?)",
                      (iid, it["id"], it["name_ar"], it["name_en"], it["unit"], store(qty), src, store(cost)))
        c.commit()
    except sqlite3.Error as e:
        c.rollback()
        return err("تعذّر الحفظ: " + str(e), 500)
    finally:
        c.close()
    return jsonify(ok=True, id=iid, org_cost=store(org_cost))
