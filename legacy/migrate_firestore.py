# -*- coding: utf-8 -*-
# ==========================================================================
# سكربت قديم (legacy) — مش جزء من التطبيق ومش بيتنفذ مع تشغيل الموقع.
# كان بيترحّل بيانات wells.db إلى Firestore مرة واحدة قبل ما نرجع لـ SQLite.
# اتنقل هنا مع store_firestore.py عشان يبقى واضح إنه تاريخ مش كود شغال.
# للاستخدام (لو احتاجتوه يومًا): python legacy/migrate_firestore.py
# ==========================================================================
"""ترحيل مرة واحدة من wells.db (SQLite) إلى Firestore.

بيستخدم نفس أرقام الصفوف القديمة (id) كحقل n، ومفتاح المستند ثابت
(well-12, item-3, purch-1, issue-2, wait-4) عشان لو اتعاد الترحيل
مايعملش نسخ مكررة.

    python legacy/migrate_firestore.py          # ترحيل
    python legacy/migrate_firestore.py --wipe   # يفضّي المجموعات الأول وبعدين يرحّل
"""
import os
import sqlite3
import sys

import store_firestore as store

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "data", "wells.db")

WELL_COLS = ["imam", "village", "area", "well_name", "well_no", "imam_phone", "location", "cycle",
             "start_date", "open_date", "depth", "last_visit", "deputy_phone", "mayor_phone", "notes"]


def rows(con, sql, args=()):
    con.row_factory = sqlite3.Row
    return [dict(r) for r in con.execute(sql, args)]


def main():
    wipe = "--wipe" in sys.argv
    con = sqlite3.connect(DB)
    con.row_factory = sqlite3.Row

    if wipe:
        for coll in store.COLLECTIONS:
            for d in store._docs(coll):
                store._retry(lambda: store.db().collection(coll).document(d["uid"]).delete())
        print("تم تفريغ المجموعات.")

    wells = rows(con, "SELECT * FROM wells ORDER BY id")
    for w in wells:
        n = int(w["id"])
        doc = {c: w.get(c) for c in WELL_COLS}
        doc.update({"n": n, "legacy_id": n, "deleted": False, "updated_at": store._now()})
        store._retry(lambda: store.db().collection(store.WELLS).document("well-%d" % n).set(doc))
    print("الآبار:", len(wells))

    waits = rows(con, "SELECT * FROM waitlist ORDER BY id")
    for r in waits:
        n = int(r["id"])
        doc = {k: r.get(k) for k in ["village", "area", "visit_date", "visited_by", "imam",
                                     "imam_phone", "guide_phone", "priority", "notes",
                                     "well_id", "converted_at"]}
        wid = r.get("well_id")
        if wid:
            w = next((x for x in wells if int(x["id"]) == int(wid)), None)
            doc["well_uid"] = ("well-%d" % int(wid)) if w else None
        doc.update({"n": n, "legacy_id": n, "deleted": False, "updated_at": store._now()})
        store._retry(lambda: store.db().collection(store.WAIT).document("wait-%d" % n).set(doc))
    print("قائمة الانتظار:", len(waits))

    items = rows(con, "SELECT * FROM inv_items ORDER BY id")
    for it in items:
        n = int(it["id"])
        doc = {k: it.get(k) for k in ["name_ar", "name_en", "unit", "qty_per_well", "price", "stock"]}
        doc.update({"n": n, "legacy_id": n, "deleted": False, "updated_at": store._now()})
        store._retry(lambda: store.db().collection(store.INV).document("item-%d" % n).set(doc))
    print("أصناف المخزن:", len(items))

    purchases = rows(con, "SELECT * FROM inv_purchases ORDER BY id")
    for p in purchases:
        n = int(p["id"])
        lines = rows(con, "SELECT * FROM inv_purchase_items WHERE purchase_id=? ORDER BY id", (p["id"],))
        doc = {k: p.get(k) for k in ["date", "kind", "wells_count", "supplier", "note", "total_cost"]}
        doc["items"] = [{"item_id": ln.get("item_id"), "item_uid": ("item-%d" % int(ln["item_id"]))
                         if ln.get("item_id") else None, "name_ar": ln.get("name_ar"),
                         "unit": ln.get("unit"), "qty": ln.get("qty"), "cost": ln.get("cost")}
                        for ln in lines]
        doc.update({"n": n, "legacy_id": n, "deleted": False, "updated_at": store._now()})
        store._retry(lambda: store.db().collection(store.PUR).document("purch-%d" % n).set(doc))
    print("المشتريات:", len(purchases))

    issues = rows(con, "SELECT * FROM inv_issues ORDER BY id")
    for i in issues:
        n = int(i["id"])
        lines = rows(con, "SELECT * FROM inv_issue_items WHERE issue_id=? ORDER BY id", (i["id"],))
        w = next((x for x in wells if int(x["id"]) == int(i["well_id"])), None)
        doc = {k: i.get(k) for k in ["well_id", "contractor", "date", "org_cost"]}
        doc["well_uid"] = ("well-%d" % int(i["well_id"])) if w else None
        doc["well_no"] = w.get("well_no") if w else None
        doc["well_name"] = w.get("well_name") if w else None
        doc["items"] = [{"item_id": ln.get("item_id"), "item_uid": ("item-%d" % int(ln["item_id"]))
                         if ln.get("item_id") else None, "name_ar": ln.get("name_ar"),
                         "name_en": ln.get("name_en"), "unit": ln.get("unit"),
                         "qty": ln.get("qty"), "source": ln.get("source"), "cost": ln.get("cost")}
                        for ln in lines]
        doc.update({"n": n, "legacy_id": n, "deleted": False, "updated_at": store._now()})
        store._retry(lambda: store.db().collection(store.ISS).document("issue-%d" % n).set(doc))
    print("الصرف:", len(issues))
    con.close()
    print("الأعداد في فايربيز:", store.counts())


if __name__ == "__main__":
    main()
