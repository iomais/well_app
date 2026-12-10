"""تطبيق ويب (Flask + SQLite) لإدارة آبار مؤسسة أمة واحدة - واجهة من اليمين لليسار."""
import io, os, re, sqlite3, datetime as dt
from flask import Flask, g, jsonify, render_template, request, send_file
import openpyxl

BASE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "data", "wells.db")
SEED = os.path.join(BASE, "data", "Wells.xlsx")

# (العمود في قاعدة البيانات، العنوان العربي، نوع الحقل)
FIELDS = [
    ("imam", "اسم الإمام", "text"),
    ("village", "اسم القرية", "text"),
    ("area", "اسم الحي", "text"),
    ("well_name", "اسم البئر", "text"),
    ("well_no", "رقم البئر", "text"),
    ("imam_phone", "رقم هاتف الإمام", "text"),
    ("location", "موقع البئر", "text"),
    ("cycle", "دورة المرور", "text"),
    ("start_date", "تاريخ الحفر", "date"),
    ("open_date", "تاريخ الافتتاح", "date"),
    ("depth", "العمق", "number"),
    ("last_visit", "تاريخ آخر مرور", "date"),
    ("deputy_phone", "رقم النائب", "text"),
    ("mayor_phone", "رقم العمدة", "text"),
    ("notes", "ملاحظات", "text"),
]
COLS = [f[0] for f in FIELDS]
AR_MONTHS = {"يناير": 1, "فبراير": 2, "مارس": 3, "أبريل": 4, "ابريل": 4, "مايو": 5, "يونيو": 6,
             "يوليو": 7, "أغسطس": 8, "اغسطس": 8, "سبتمبر": 9, "أكتوبر": 10, "اكتوبر": 10,
             "نوفمبر": 11, "ديسمبر": 12}

app = Flask(__name__)
app.config["DB"] = DB


def db():
    if "db" not in g:
        g.db = sqlite3.connect(DB)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_):
    d = g.pop("db", None)
    if d:
        d.close()


def norm_date(v):
    """يحوّل أي تاريخ (datetime أو نص مثل 28-مارس-2026) إلى YYYY-MM-DD."""
    if v in (None, ""):
        return None
    if isinstance(v, (dt.datetime, dt.date)):
        return v.strftime("%Y-%m-%d")
    s = str(v).strip()
    m = re.match(r"^(\d{1,2})-(\S+)-(\d{4})$", s)
    if m and m.group(2) in AR_MONTHS:
        return f"{m.group(3)}-{AR_MONTHS[m.group(2)]:02d}-{int(m.group(1)):02d}"
    return s


def clean(v, kind):
    if v is None or str(v).strip() in ("", "-", "--", "-------", "--------"):
        return None
    if kind == "date":
        return norm_date(v)
    if kind == "number":
        try:
            return float(v) if "." in str(v) else int(v)
        except ValueError:
            return None
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def init_db():
    os.makedirs(os.path.dirname(DB), exist_ok=True)
    con = sqlite3.connect(DB)
    con.execute("CREATE TABLE IF NOT EXISTS wells (id INTEGER PRIMARY KEY AUTOINCREMENT, "
                + ", ".join(f"{c} TEXT" if c != "depth" else "depth REAL" for c in COLS) + ")")
    # ترقية قاعدة بيانات قديمة: إضافة أي عمود جديد (زي «ملاحظات») من غير ما نلمس البيانات
    have = {r[1] for r in con.execute("PRAGMA table_info(wells)")}
    for c in COLS:
        if c not in have:
            con.execute(f"ALTER TABLE wells ADD COLUMN {c} TEXT")
    if con.execute("SELECT COUNT(*) FROM wells").fetchone()[0] == 0 and os.path.exists(SEED):
        ws = openpyxl.load_workbook(SEED, data_only=True).active
        for row in ws.iter_rows(min_row=3, values_only=True):
            vals = row[1:14]
            if not any(v not in (None, "") for v in vals):
                continue
            rec = [clean(v, f[2]) for v, f in zip(vals, FIELDS)]
            con.execute(f"INSERT INTO wells ({','.join(COLS)}) VALUES ({','.join('?' * len(COLS))})", rec)
    con.commit()
    con.close()


def payload():
    data = request.get_json(force=True)
    return [clean(data.get(c), k) for c, _, k in FIELDS]


@app.get("/")
def index():
    return render_template("index.html", fields=[{"key": c, "label": l, "type": t} for c, l, t in FIELDS])


@app.get("/api/wells")
def list_wells():
    return jsonify([dict(r) for r in db().execute("SELECT * FROM wells ORDER BY id")])


@app.post("/api/wells")
def add_well():
    vals = payload()
    rid = (request.get_json(force=True) or {}).get("id")  # لإرجاع بئر محذوف بنفس رقمه (تراجع)
    cols = (["id"] if rid else []) + COLS
    cur = db().execute(f"INSERT INTO wells ({','.join(cols)}) VALUES ({','.join('?' * len(cols))})",
                       ([int(rid)] if rid else []) + vals)
    db().commit()
    return jsonify(dict(db().execute("SELECT * FROM wells WHERE id=?", (cur.lastrowid,)).fetchone())), 201


@app.put("/api/wells/<int:wid>")
def edit_well(wid):
    db().execute(f"UPDATE wells SET {','.join(c + '=?' for c in COLS)} WHERE id=?", payload() + [wid])
    db().commit()
    return jsonify(dict(db().execute("SELECT * FROM wells WHERE id=?", (wid,)).fetchone()))


@app.delete("/api/wells/<int:wid>")
def del_well(wid):
    db().execute("DELETE FROM wells WHERE id=?", (wid,))
    db().commit()
    return "", 204


@app.get("/export.xlsx")
def export():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "الآبار"
    ws.sheet_view.rightToLeft = True
    # اسم البئر جنب المسلسل في التصدير كمان
    exp = ["well_name"] + [c for c in COLS if c != "well_name"]
    lbl = {c: l for c, l, _ in FIELDS}
    ws.append(["م"] + [lbl[c] for c in exp])
    for i, r in enumerate(db().execute("SELECT * FROM wells ORDER BY id"), 1):
        ws.append([i] + [r[c] for c in exp])
    for c in ws[1]:
        c.font = openpyxl.styles.Font(bold=True)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 20
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="Wells.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


from inventory import bp as inventory_bp, init_inv  # noqa: E402
from waitlist import bp as waitlist_bp, init_wait  # noqa: E402
app.register_blueprint(inventory_bp)
app.register_blueprint(waitlist_bp)
init_db()
init_inv(DB)
init_wait(DB)
if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
