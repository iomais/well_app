# -*- coding: utf-8 -*-
"""قائمة الانتظار: قرى اتزارت ولسه ما اتفقناش. جدول waitlist منفصل، ما بيمسش جدول wells."""
import re
import sqlite3
from datetime import datetime

from flask import Blueprint, current_app, jsonify, render_template, request

bp = Blueprint("waitlist", __name__)

COLS = ["id", "village", "area", "visit_date", "visited_by", "imam", "imam_phone",
        "guide_phone", "priority", "notes", "well_id", "converted_at"]
TEXT = ["village", "area", "visited_by", "imam", "imam_phone", "guide_phone", "notes"]

SCHEMA = """CREATE TABLE IF NOT EXISTS waitlist (
  id INTEGER PRIMARY KEY AUTOINCREMENT, village TEXT NOT NULL, area TEXT, visit_date TEXT,
  visited_by TEXT, imam TEXT, imam_phone TEXT, guide_phone TEXT, priority INTEGER,
  notes TEXT, well_id INTEGER, converted_at TEXT)"""


def init_wait(path):
    con = sqlite3.connect(path)
    con.execute(SCHEMA)
    con.commit()
    con.close()


def conn():
    c = sqlite3.connect(current_app.config["DB"], timeout=10)
    c.row_factory = sqlite3.Row
    return c


def err(msg, code=400):
    return jsonify(error=msg), code


@bp.get("/waitlist")
def page():
    return render_template("waitlist.html")


@bp.get("/api/waitlist")
def listing():
    c = conn()
    rows = [dict(r) for r in c.execute(
        "SELECT w.*, x.well_name AS well_name, x.well_no AS well_no FROM waitlist w "
        "LEFT JOIN wells x ON x.id = w.well_id "
        "ORDER BY (w.converted_at IS NOT NULL), (w.priority IS NULL), w.priority, w.id")]
    c.close()
    return jsonify(rows)


@bp.get("/api/waitlist/<int:wid>")
def one(wid):
    c = conn()
    r = c.execute("SELECT * FROM waitlist WHERE id=?", (wid,)).fetchone()
    c.close()
    return (jsonify(dict(r)), 200) if r else err("غير موجود", 404)


@bp.post("/api/waitlist")
def add():
    d = request.get_json(force=True) or {}
    rec = {k: (str(d.get(k) or "").strip() or None) for k in TEXT}
    if not rec["village"]:
        return err("اسم القرية مطلوب.")
    vd = str(d.get("visit_date") or "").strip()
    if vd and not re.match(r"^\d{4}-\d{2}-\d{2}$", vd):
        return err("تاريخ الزيارة غير صحيح.")
    pr = d.get("priority")
    if pr in (None, ""):
        pr = None
    else:
        try:
            pr = int(pr)
        except (TypeError, ValueError):
            return err("الأولوية رقم من 1 إلى 10.")
        if not 1 <= pr <= 10:
            return err("الأولوية رقم من 1 إلى 10.")
    c = conn()
    cur = c.execute(
        "INSERT INTO waitlist (village,area,visit_date,visited_by,imam,imam_phone,guide_phone,priority,notes) "
        "VALUES (?,?,?,?,?,?,?,?,?)",
        (rec["village"], rec["area"], vd or None, rec["visited_by"], rec["imam"], rec["imam_phone"],
         rec["guide_phone"], pr, rec["notes"]))
    c.commit()
    c.close()
    return jsonify(ok=True, id=cur.lastrowid), 201


@bp.post("/api/waitlist/<int:wid>/convert")
def convert(wid):
    d = request.get_json(force=True) or {}
    c = conn()
    well = c.execute("SELECT id FROM wells WHERE id=?", (d.get("well_id"),)).fetchone()
    if not well:
        c.close()
        return err("البئر غير موجود.", 404)
    cur = c.execute("UPDATE waitlist SET well_id=?, converted_at=? WHERE id=? AND converted_at IS NULL",
                    (well["id"], datetime.now().strftime("%Y-%m-%d %H:%M"), wid))
    c.commit()
    c.close()
    return (jsonify(ok=True), 200) if cur.rowcount else err("السطر متحول قبل كده أو غير موجود.", 409)


@bp.post("/api/waitlist/<int:wid>/unconvert")
def unconvert(wid):  # للتراجع (Ctrl+Z) عن إضافة البئر
    c = conn()
    c.execute("UPDATE waitlist SET well_id=NULL, converted_at=NULL WHERE id=?", (wid,))
    c.commit()
    c.close()
    return jsonify(ok=True)
