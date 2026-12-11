# -*- coding: utf-8 -*-
"""قائمة الانتظار: قرى اتزارت ولسه ما اتفقناش. مجموعة waitlist منفصلة في Firestore."""
import re

from flask import Blueprint, jsonify, render_template, request

import os

# نفس اختيار طبقة البيانات اللي في app.py: SQLite محلي افتراضيًا،
# وفايربيز بس لو WELLS_BACKEND=firestore.
if os.environ.get("WELLS_BACKEND", "sqlite").strip().lower() == "firestore":
    import store  # noqa: E402
else:
    import store_sqlite as store  # noqa: E402

bp = Blueprint("waitlist", __name__)

TEXT = ["village", "area", "visited_by", "imam", "imam_phone", "guide_phone", "notes"]


def err(msg, code=400):
    return jsonify(error=msg), code


@bp.get("/waitlist")
def page():
    return render_template("waitlist.html")


@bp.get("/api/waitlist")
def listing():
    return jsonify(store.waitlist())


@bp.get("/api/waitlist/<int:wid>")
def one(wid):
    r = store.wait_by_id(wid)
    return (jsonify(r), 200) if r else err("غير موجود", 404)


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
    rec.update({"visit_date": vd or None, "priority": pr, "well_id": None, "converted_at": None})
    return jsonify(ok=True, id=store.add_wait(rec)), 201


@bp.post("/api/waitlist/<int:wid>/convert")
def convert(wid):
    d = request.get_json(force=True) or {}
    try:
        well_n = int(d.get("well_id"))
    except (TypeError, ValueError):
        return err("البئر غير موجود.", 404)
    if not store._find(store.WELLS, well_n):
        return err("البئر غير موجود.", 404)
    if not store.wait_convert(wid, well_n):
        return err("السطر متحول قبل كده أو غير موجود.", 409)
    return jsonify(ok=True)


@bp.post("/api/waitlist/<int:wid>/unconvert")
def unconvert(wid):  # للتراجع (Ctrl+Z) عن إضافة البئر
    store.wait_unconvert(wid)
    return jsonify(ok=True)
