"""تطبيق ويب (Flask + قاعدة SQLite محلية) لإدارة آبار مؤسسة أمة واحدة - واجهة من اليمين لليسار."""
import hashlib, hmac, io, json, os, re, secrets, socket, time, datetime as dt
from flask import (Flask, Response, jsonify, redirect, render_template, request,
                   send_file, session, url_for)
import openpyxl

# طبقة البيانات: قاعدة SQLite المحلية فقط (data/wells.db على نفس الجهاز).
# مسار Firestore القديم اتشال: store.py اتنقل لمجلد legacy/ ومش بيتحمّل هنا خالص.
# لو WELLS_BACKEND=firestore لسه موجود في البيئة بنتجاهله ونطبع تنبيه، عشان التطبيق مايقفش.
BACKEND = os.environ.get("WELLS_BACKEND", "sqlite").strip().lower()
if BACKEND == "firestore":
    print("[تنبيه] WELLS_BACKEND=firestore اتشال من التطبيق — شغال على قاعدة SQLite المحلية.")
    BACKEND = "sqlite"
import store_sqlite as store  # noqa: E402

BASE = os.environ.get("WELLS_BASE") or os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE, "data", "wells.db")          # القاعدة القديمة: للترحيل والنسخ بس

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
            f = float(v)
        except (TypeError, ValueError):
            return None
        return int(f) if f.is_integer() else f
    if isinstance(v, float) and v.is_integer():
        v = int(v)
    return str(v).strip()


def _clean_val(v):
    """أي نص "null" قديم بيطلع فاضي في التصدير والطباعة."""
    if isinstance(v, str) and v.strip().lower() == "null":
        return ""
    return v


def payload():
    data = request.get_json(force=True)
    out = {c: clean(data.get(c), k) for c, _, k in FIELDS}
    # الموقع عشري دايماً، مهما كانت الصيغة اللي اتكتبت أو اتلصقت
    if out.get("location"):
        out["location"] = store._norm_loc_text(out["location"])
    return out


# ===================== تسجيل الدخول =====================
# لو متغير APP_PASSWORD متظبط، كل الصفحات بتحتاج دخول. لو مش متظبط، الموقع
# بيفضل زي ما هو (للتشغيل المحلي). مسارات المزامنة ليها توكن لوحدها.

app.secret_key = os.environ.get("APP_SECRET", "") or secrets.token_hex(32)
OPEN_PATHS = ("/login", "/logout", "/api/sync/pull", "/api/sync/push")


def _password():
    return os.environ.get("APP_PASSWORD", "")


def _logged_in():
    return bool(session.get("auth"))


@app.before_request
def _require_login():
    # مسارات المزامنة بتتحمي بتوكنها، ولازم تسمح بـOPTIONS (طلب المتصفح المبدئي) من غير دخول
    if request.method == "OPTIONS" and request.path.startswith("/api/sync/"):
        return None
    if not _password():
        return None
    if request.path in OPEN_PATHS or request.path.startswith("/static"):
        return None
    if _logged_in():
        return None
    if request.path.startswith("/api/"):
        return jsonify(error="غير مصرح."), 401
    return redirect(url_for("login"))


@app.get("/login")
def login():
    if not _password():
        return redirect(url_for("index"))
    return render_template("login.html", error=None)


@app.post("/login")
def login_post():
    if not _password():
        return redirect(url_for("index"))
    given = (request.form.get("password") or "").strip()
    if hmac.compare_digest(given, _password()):
        session["auth"] = True
        session.permanent = True
        return redirect(url_for("index"))
    return render_template("login.html", error="الباسورد غلط."), 401


@app.get("/logout")
def logout():
    session.clear()
    return redirect(url_for("login"))


@app.get("/")
def index():
    return render_template("index.html", fields=[{"key": c, "label": l, "type": t} for c, l, t in FIELDS])


@app.get("/map")
def map_page():
    """صفحة الخريطة: كل الآبار اللي عندها إحداثيات على خريطة واحدة."""
    return render_template("map.html")


@app.get("/api/wells")
def list_wells():
    return jsonify(store.wells())


@app.post("/api/wells")
def add_well():
    data = request.get_json(force=True) or {}
    rid = data.get("id")  # لإرجاع بئر محذوف بنفس رقمه (تراجع)
    vals = payload()
    uid = None
    if rid:
        old = store.find_any(store.WELLS, rid)
        uid = old["uid"] if old else None
    row = store.add_well(vals, uid=uid, n=int(rid) if rid else None)
    store.stamp(store.WELLS, row["id"], [f for f, v in vals.items() if v is not None])
    return jsonify(row), 201


@app.put("/api/wells/<int:wid>")
def edit_well(wid):
    d = store._find(store.WELLS, wid)
    if not d:
        return jsonify(error="البئر غير موجود."), 404
    return jsonify(store.save_well(d["uid"], payload()))


@app.post("/api/wells/<int:wid>/broken")
def set_well_broken(wid):
    """تبديل عاطل/مفتوح: البئر اللي عليه تاريخ افتتاح بس. التواريخ مبتتلمسش."""
    d = store._find(store.WELLS, wid)
    if not d:
        return jsonify(error="البئر غير موجود."), 404
    val = 1 if (request.get_json(silent=True) or {}).get("broken") else 0
    return jsonify(store.save_well(d["uid"], {"broken": val}))


@app.delete("/api/wells/<int:wid>")
def del_well(wid):
    d = store._find(store.WELLS, wid)
    if d:
        store.delete_well(d["uid"])
    return "", 204


@app.get("/export.xlsx")
def export():
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "الآبار"
    ws.sheet_view.rightToLeft = True
    exp = ["well_name"] + [c for c in COLS if c != "well_name"]
    lbl = {c: l for c, l, _ in FIELDS}
    ws.append(["م"] + [lbl[c] for c in exp])
    for i, r in enumerate(store.wells(), 1):
        ws.append([i] + [_clean_val(r.get(c)) for c in exp])
    for c in ws[1]:
        c.font = openpyxl.styles.Font(bold=True)
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = 20
    buf = io.BytesIO()
    wb.save(buf)
    buf.seek(0)
    return send_file(buf, as_attachment=True, download_name="Wells.xlsx",
                     mimetype="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")


# ===================== النسخة الاحتياطية (JSON) =====================

@app.after_request
def _cors_sync(resp):
    """التطبيق صفحته محلية (file://) فالمتصفح بيعمل طلب مبدئي ويحتاج سماح من السيرفر."""
    if request.path.startswith("/api/sync/"):
        resp.headers["Access-Control-Allow-Origin"] = "*"
        resp.headers["Access-Control-Allow-Headers"] = "Authorization, Content-Type"
        resp.headers["Access-Control-Allow-Methods"] = "GET, POST, OPTIONS"
        resp.headers["Access-Control-Max-Age"] = "86400"
    return resp


# ===================== المزامنة مع تطبيق الأندرويد =====================
# محمية بتوكن بسيط (متغير البيئة SYNC_TOKEN). مش مفتاح الخدمة ولا باسورد المستخدمين.

def _sync_token():
    return os.environ.get("SYNC_TOKEN", "").strip()


def _sync_allowed():
    # في الوضع المحلي (الافتراضي) مفيش توكن مزامنة: السيرفر على جهاز
    # واحد على الشبكة المحلية، وصاحب الجهاز هو الوحيد اللي بيوصل له.
    # وضع فايربيز (WELLS_BACKEND=firestore) لسه بيمر على فحص التوكن زي ما هو.
    if BACKEND != "firestore":
        return True
    want = _sync_token()
    if not want:
        return False
    got = request.headers.get("Authorization", "").replace("Bearer ", "").strip()
    return got and got == want


@app.get("/api/sync/pull")
def sync_pull_route():
    if not _sync_allowed():
        return jsonify(error="غير مصرح."), 401
    return jsonify(store.sync_pull())


def lan_ips():
    """عناوين الجهاز على الشبكة المحلية، الأنسب للاستخدام الأول.

    الراوتر (أو الهوت سبوت) بيدّي الكمبيوتر عنوان جديد كل ما الشبكة تتغير، فبنرجّع
    كل العناوين المحلية عندنا عشان الصفحة تعرضهم كلهم، والتطبيق يجرّبهم كلهم.
    """
    out = []

    def add(ip):
        ip = (ip or "").strip()
        if not ip or ip.startswith("127.") or ip in out:
            return
        if not re.match(r"^(10\.|192\.168\.|172\.(1[6-9]|2[0-9]|3[01])\.)", ip):
            return
        out.append(ip)

    # 1) العنوان اللي الراوت الافتراضي بيمشي منه (أغلب الظن اللي التليفون شايفه)
    for target in ("192.168.1.1", "192.168.43.1", "8.8.8.8"):
        sock = None
        try:
            sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            sock.settimeout(0.4)
            sock.connect((target, 80))
            add(sock.getsockname()[0])
        except OSError:
            pass
        finally:
            if sock is not None:
                try:
                    sock.close()
                except OSError:
                    pass

    # 2) باقي كروت الشبكة على الجهاز
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(info[4][0])
    except OSError:
        pass
    return out


def lan_ip():
    ips = lan_ips()
    return ips[0] if ips else ""


@app.get("/api/sync/ping")
def sync_ping():
    """التطبيق بيسأل: مين في الشبكة ده عليه البرنامج؟ بيرد من غير توكن، وبيعرّف نفسه بس."""
    return jsonify(app="wells", ok=True, port=request_port())


def request_port():
    host = request.host or ""
    if ":" in host:
        port = host.rsplit(":", 1)[1]
        if port.isdigit():
            return port
    return "443" if request.is_secure else "80"


@app.get("/sync-config")
def sync_config_page():
    """صفحة فيها لينك الموقع وكود المزامنة، عشان تتنسخوا مرة واحدة في التطبيق.
    محمية بنفس باسورد الموقع (قبل الطلب العام)."""
    url = request.url_root.rstrip("/")
    token = _sync_token()
    html = """<!doctype html>
<html lang="ar" dir="rtl"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>كود المزامنة — آبار أمة واحدة</title>
<style>
:root{--g:#0f6b52;--line:#dfe7e2;--bg:#f6f8f7}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);font:15px/1.6 system-ui,"Segoe UI",Tahoma,sans-serif;color:#12211c}
.wrap{max-width:520px;margin:0 auto;padding:22px 16px 40px}
h1{font-size:17px;margin:0 0 4px}
p.s{margin:0 0 18px;font-size:12.5px;opacity:.72}
.card{background:#fff;border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:14px}
.k{font-size:12px;opacity:.7;margin-bottom:6px}
.v{display:flex;gap:8px;align-items:stretch}
code{flex:1 1 auto;min-width:0;font:12.5px/1.5 ui-monospace,Menlo,Consolas,monospace;direction:ltr;text-align:left;background:#f2f5f4;border:1px solid var(--line);border-radius:9px;padding:9px 10px;overflow-wrap:anywhere}
button{flex:0 0 auto;font:inherit;font-size:12.5px;padding:9px 12px;border-radius:9px;border:1px solid var(--g);background:var(--g);color:#fff;cursor:pointer}
button.ghost{background:#fff;color:var(--g)}
ol{margin:6px 0 0;padding-inline-start:18px;font-size:13px}
a.back{display:inline-block;margin-bottom:10px;font-size:12.5px;color:var(--g);text-decoration:none}
li{margin-bottom:6px}
</style></head><body><div class="wrap">
<a class="back" href="/">↩ رجوع للآبار</a>
<h1>كود المزامنة</h1>
<p class="s">دي البيانات اللي التطبيق محتاجها مرة واحدة. انسخ الاتنين وحطّهم في التطبيق من زرار «إعدادات».</p>
<div class="card"><div class="k">لينك الموقع</div>
  <div class="v"><code id="u">__URL__</code><button type="button" onclick="cp('u',this)">نسخ</button></div></div>
<div class="card"><div class="k">كود المزامنة</div>
  <div class="v"><code id="t">__TOKEN__</code><button type="button" onclick="cp('t',this)">نسخ</button></div></div>
<div class="card"><div class="k">الخطوات في التطبيق</div>
<ol><li>افتح التطبيق واضغط زرار «إعدادات».</li>
<li>الصق لينك الموقع، وبعده كود المزامنة.</li>
<li>اضغط «حفظ»، وبعدها زرار «مزامنة» هيشتغل.</li></ol></div>
</div>
<script>
function cp(id, b){var el=document.getElementById(id);var txt=el.textContent;
 var done=function(){var o=b.textContent;b.textContent='تم النسخ';setTimeout(function(){b.textContent=o;},1400);};
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(txt).then(done,done);}
 else{var r=document.createRange();r.selectNodeContents(el);var s=window.getSelection();s.removeAllRanges();s.addRange(r);try{document.execCommand('copy');}catch(e){}done();}
}
</script></body></html>"""
    if BACKEND != "firestore":
        # الوضع المحلي: مفيش كود مزامنة خالص — عنوان الكمبيوتر بس.
        token_card = ('<div class="card"><div class="k">كود المزامنة</div>\n'
                      '  <div class="v"><code id="t">__TOKEN__</code>'
                      '<button type="button" onclick="cp(\'t\',this)">نسخ</button></div></div>')
        html = html.replace(token_card, '')
        html = html.replace('<title>كود المزامنة — آبار أمة واحدة</title>',
                            '<title>إعدادات المزامنة — آبار أمة واحدة</title>')
        html = html.replace('<h1>كود المزامنة</h1>', '<h1>إعدادات المزامنة</h1>')
        # عنوان التليفون لازم يبقى IP الجهاز على الواي فاي، مش 127.0.0.1
        port = request_port()
        ips = lan_ips()
        local_url = "http://127.0.0.1:%s" % port
        url_card = ('<div class="card"><div class="k">لينك الموقع</div>\n'
                    '  <div class="v"><code id="u">__URL__</code>'
                    '<button type="button" onclick="cp(\'u\',this)">نسخ</button></div></div>')
        if ips:
            parts = []
            for i, one in enumerate(ips):
                label = ('للتليفون — ده اللي تكتبه في خانة «عنوان الكمبيوتر»' if i == 0
                         else 'للتليفون — جرّب ده لو اللي فوق مش شغال')
                parts.append('<div class="card"><div class="k">%s</div>\n'
                             '  <div class="v"><code id="u%d">http://%s:%s</code>'
                             '<button type="button" onclick="cp(\'u%d\',this)">نسخ</button></div></div>'
                             % (label, i, one, port, i))
            cards = ''.join(parts) + ('<div class="card"><div class="k">على الكمبيوتر نفسه — مش للتليفون</div>\n'
                     '  <div class="v"><code id="c">__LOCAL__</code>'
                     '<button type="button" onclick="cp(\'c\',this)">نسخ</button></div></div>')
        else:
            cards = ('<div class="card"><div class="k">عنوان التليفون</div>'
                     '<p class="s">مش لاقي عنوان الجهاز على الشبكة. اتأكد إن الكمبيوتر متصل بالواي فاي، '
                     'وبعدين اقفل الشاشة السوداء وشغّل run_local.bat تاني — هو بيطبع العنوان. '
                     'أو اكتب في cmd: ipconfig وخد IPv4 Address.</p></div>\n'
                     '<div class="card"><div class="k">على الكمبيوتر نفسه</div>\n'
                     '  <div class="v"><code id="c">__LOCAL__</code>'
                     '<button type="button" onclick="cp(\'c\',this)">نسخ</button></div></div>')
        html = html.replace(url_card, cards)
        html = html.replace("__LOCAL__", local_url)
        html = html.replace(
            'دي البيانات اللي التطبيق محتاجها مرة واحدة. انسخ الاتنين وحطّهم في التطبيق من زرار «إعدادات».',
            'التطبيق بيدوّر على الكمبيوتر في الشبكة لوحده، فمش محتاج تكتب حاجة كل مرة. '
            'العنوان هنا للتليفون — عنوان 127.0.0.1 بيشتغل على الكمبيوتر نفسه بس ومش هيفتح من التليفون.')
        html = html.replace(
            '<ol><li>افتح التطبيق واضغط زرار «إعدادات».</li>\n'
            '<li>الصق لينك الموقع، وبعده كود المزامنة.</li>\n'
            '<li>اضغط «حفظ»، وبعدها زرار «مزامنة» هيشتغل.</li></ol>',
            '<ol><li>افتح التطبيق ودوس أيقونة الترس (الإعدادات) فوق على الشمال.</li>\n'
            '<li>الصق عنوان الكمبيوتر في خانة «عنوان الكمبيوتر» واضغط «حفظ».</li>\n'
            '<li>ارجع ودوس زرار Sync — كده التطبيق متزامن مع الجهاز.</li></ol>')
    html = html.replace("__URL__", url).replace("__TOKEN__", token)
    return Response(html, mimetype="text/html")


@app.post("/api/sync/push")
def sync_push_route():
    if not _sync_allowed():
        return jsonify(error="غير مصرح."), 401
    body = request.get_json(force=True, silent=True) or {}
    rows = body.get("rows") or {}
    if not isinstance(rows, dict):
        return jsonify(error="شكل البيانات غير صحيح."), 400
    batch = body.get("batch")
    app_log = body.get("log") or []
    if not isinstance(app_log, list):
        app_log = []
    try:
        return jsonify(store.sync_push(rows, batch=batch, app_log=app_log))
    except Exception as e:  # noqa: BLE001
        return jsonify(error="تعذّر الحفظ: " + str(e)), 500


# ===================== النسخ الاحتياطي =====================
# صيغة واحدة (format 2) بيكتبها ويقراها الموقع والتطبيق:
#   {"app":"wells","format":2,"source":"site|android","generated_at":"...",
#    "counts":{...},"data":{"wells":[...],"waitlist":[...],"inventory":[...],
#                           "purchases":[...],"issues":[...]}}
# وبنقبل كمان النسخ القديمة: نسخ الموقع القديمة (app=wells_app) ونسخ التطبيق القديمة
# (جداول مسطّحة: wells / inv_items / inv_purchases / inv_purchase_items / ...).

BACKUP_DIR = os.path.join(BASE, "data", "backups")
BACKUP_KEEP = 20          # عدد نسخ الأمان اللي بنحتفظ بيها
BACKUP_KEYS = ("wells", "waitlist", "inventory", "purchases", "issues")


def _backup_doc(data, source="site"):
    """غلاف النسخة الاحتياطية بالصيغة الموحّدة."""
    now = dt.datetime.now()
    return {
        "app": "wells",
        "format": 2,
        "source": source,
        "generated_at": now.strftime("%Y-%m-%d %H:%M"),
        "counts": {k: len(data.get(k) or []) for k in BACKUP_KEYS},
        "data": {k: (data.get(k) or []) for k in BACKUP_KEYS},
    }


def _as_list(v):
    return v if isinstance(v, list) else []


def _int0(v):
    try:
        return int(v or 0)
    except (TypeError, ValueError):
        return 0


def backup_canonical(payload):
    """يقرا أي صيغة نسخة احتياطية (الموقع أو التطبيق، جديدة أو قديمة)
    ويرجّع {"wells":[...],"waitlist":[...],"inventory":[...],"purchases":[...],"issues":[...]}
    أو None لو الملف مش نسخة مفهومة."""
    if not isinstance(payload, dict):
        return None

    # 1) الصيغة الموحّدة (format 2) ونسخ الموقع القديمة (app=wells_app): عندهم data
    data = payload.get("data")
    if isinstance(data, dict) and isinstance(data.get("wells"), list):
        return {k: _as_list(data.get(k)) for k in BACKUP_KEYS}

    # 2) نسخ التطبيق القديمة: جداول مسطّحة على مستوى الملف
    if isinstance(payload.get("wells"), list):
        pur = [dict(r) for r in _as_list(payload.get("inv_purchases")) or _as_list(payload.get("purchases"))]
        iss = [dict(r) for r in _as_list(payload.get("inv_issues")) or _as_list(payload.get("issues"))]
        p_items = _as_list(payload.get("inv_purchase_items"))
        i_items = _as_list(payload.get("inv_issue_items"))
        for r in pur:
            if not _as_list(r.get("items")):
                pid = _int0(r.get("id") or r.get("n"))
                r["items"] = [it for it in p_items if _int0(it.get("purchase_id")) == pid]
        for r in iss:
            if not _as_list(r.get("items")):
                iid = _int0(r.get("id") or r.get("n"))
                r["items"] = [it for it in i_items if _int0(it.get("issue_id")) == iid]
        return {
            "wells": [dict(r) for r in _as_list(payload.get("wells"))],
            "waitlist": [dict(r) for r in _as_list(payload.get("waitlist"))],
            "inventory": [dict(r) for r in (_as_list(payload.get("inv_items")) or _as_list(payload.get("inventory")))],
            "purchases": pur,
            "issues": iss,
        }
    return None


def _save_safety_copy():
    """نسخة من الداتا الحالية قبل أي استرجاع. بترجّع مسار نسبي أو ''."""
    try:
        os.makedirs(BACKUP_DIR, exist_ok=True)
        name = "before-restore-" + dt.datetime.now().strftime("%Y-%m-%d-%H%M%S") + ".json"
        path = os.path.join(BACKUP_DIR, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(_backup_doc(store.dump()), f, ensure_ascii=False, indent=1)
        olds = sorted(f for f in os.listdir(BACKUP_DIR)
                      if f.startswith("before-restore-") and f.endswith(".json"))
        for old in olds[:-BACKUP_KEEP]:
            try:
                os.remove(os.path.join(BACKUP_DIR, old))
            except OSError:
                pass
        return "data/backups/" + name
    except Exception:  # noqa: BLE001
        return ""


@app.get("/api/sync/state")
def sync_state_route():
    """تشخيص سريع: السيرفر بيقرا من أنهي ملف، وفيه كام صف، وآخر سطور السجل، وبئر بالرقم لو طلب."""
    if not _sync_allowed():
        return jsonify(error="غير مصرح."), 401
    out = {"db": store.DB_PATH, "exists": os.path.exists(store.DB_PATH),
           "counts": store.counts(), "log_tail": store.log_tail(5)}
    no = (request.args.get("well_no") or "").strip()
    if no:
        rows = [r for r in store.wells() if str(r.get("well_no") or "").strip() == no]
        out["well"] = rows
    return jsonify(out)


@app.get("/api/sync/log")
def sync_log_route():
    """سجل المزامنة: آخر الدفعات مع كل تغيير (خانة، من، إلى، الاتجاه، الحالة)."""
    if not _sync_allowed():
        return jsonify(error="غير مصرح."), 401
    try:
        limit = int(request.args.get("limit") or 200)
    except (TypeError, ValueError):
        limit = 200
    return jsonify(store.log_tail(max(10, min(limit, 1000))))


@app.get("/backup.json")
def backup():
    """ملف JSON فيه كل الداتا (الآبار، الانتظار، المخزن، المشتريات، الصرف بسطورهم)."""
    data = store.dump()
    body = json.dumps(_backup_doc(data), ensure_ascii=False, indent=1)
    name = "wells-backup-" + dt.datetime.now().strftime("%Y-%m-%d-%H%M") + ".json"
    return Response(body, mimetype="application/json; charset=utf-8",
                    headers={"Content-Disposition": 'attachment; filename="%s"' % name})


@app.post("/backup/restore")
def restore():
    """يستبدل كل الداتا باللي في الملف (نسخة الموقع أو التطبيق، جديدة أو قديمة).
    بياخد نسخة أمان من الداتا الحالية الأول، وبيرجّع أعداد اللي اترجع."""
    payload_ = request.get_json(force=True, silent=True) or {}
    data = backup_canonical(payload_)
    if data is None:
        return jsonify(error="الملف مش نسخة احتياطية مفهومة — لا من الموقع ولا من التطبيق."), 400
    if not data.get("wells"):
        return jsonify(error="النسخة دي فيها صفر بئر — مش هستبدل الداتا الحالية بملف فاضي."), 400
    before = _save_safety_copy()
    try:
        counts = store.restore(data)
    except Exception as e:  # noqa: BLE001
        extra = (" — الداتا القديمة محفوظة في " + before) if before else ""
        return jsonify(error="تعذّر الاسترجاع: " + str(e) + extra), 500
    return jsonify(ok=True, counts=counts, before=before,
                   restored={k: len(data.get(k) or []) for k in BACKUP_KEYS})


from inventory import bp as inventory_bp, init_inv  # noqa: E402
from waitlist import bp as waitlist_bp  # noqa: E402
app.register_blueprint(inventory_bp)
app.register_blueprint(waitlist_bp)
init_inv()
# ===================== تاب واحد بس =====================
# البرنامج بيفتح تاب واحد في المتصفح، والتاب ده لوحده اللي بياخد القفل. أي تاب تاني
# (عنوان متنسوخ من شريط العنوان، تاب جديد، أو العنوان مكتوب بالإيد) بيترفض من غير ما
# يشوف أو يكتب أي بيانات. القفل بيطير لوحده لو التاب اتقفل أو المتصفح اتقفل: مفيش نبض
# لمدة TAB_TTL ثانية، فأول تاب جديد (من أيقونة البرنامج) بياخده على طول — مفيش قفل دايم.
TAB_TTL = 8.0
# القفل بيشتغل بس لما البرنامج هو اللي بيشغّل السيرفر (نسخة الـexe أو run_local.bat).
# تشغيل app.py لوحده للتطوير بيفضل زي ما هو، من غير قفل تاب.
TAB_ON = bool(os.environ.get("WELLS_TAB_CLAIM") or os.environ.get("WELLS_TAB_SECRET"))
TAB_LOCK = {"owner": "", "beat": 0.0, "last": "", "closed": 0.0,
            "claim": os.environ.get("WELLS_TAB_CLAIM") or secrets.token_urlsafe(16)}
TAB_SECRET = os.environ.get("WELLS_TAB_SECRET", "")
TAB_MSG = "البرنامج مفتوح في تاب تاني. اقفل التاب ده وارجع للتاب اللي فتحه البرنامج، أو دوس على أيقونة البرنامج من جديد."


def _tab_alive():
    return bool(TAB_LOCK["owner"]) and (time.time() - TAB_LOCK["beat"]) < TAB_TTL


def _tab_of(req):
    return req.headers.get("X-Wells-Tab") or req.args.get("tab") or ""


@app.post("/api/tab/claim")
def tab_claim():
    """التاب اللي فتحه البرنامج بياخد القفل بتوكن لمرة واحدة."""
    k = (request.get_json(silent=True) or {}).get("k") or ""
    if not k or k != TAB_LOCK["claim"]:
        return jsonify(ok=False, reason="used"), 409
    if _tab_alive():
        return jsonify(ok=False, reason="busy"), 409
    TAB_LOCK["claim"] = ""                       # التوكن بيحرق نفسه: العنوان المنسوخ مابيشتغلش تاني
    TAB_LOCK["owner"] = secrets.token_urlsafe(12)
    TAB_LOCK["last"] = TAB_LOCK["owner"]
    TAB_LOCK["beat"] = time.time()
    return jsonify(ok=True, tab=TAB_LOCK["owner"])


@app.post("/api/tab/beat")
def tab_beat():
    tab = (request.get_json(silent=True) or {}).get("tab") or _tab_of(request)
    if tab and tab == TAB_LOCK["owner"]:
        TAB_LOCK["beat"] = time.time()
        return jsonify(ok=True)
    # نفس التاب بيرجع بعد إعادة تحميل أو رجوع من تاب تاني: بياخد القفل تاني لو فاضي
    if tab and tab == TAB_LOCK["last"] and not _tab_alive():
        TAB_LOCK["owner"] = tab
        TAB_LOCK["beat"] = time.time()
        return jsonify(ok=True, reclaimed=True)
    return jsonify(ok=False, busy=_tab_alive()), 409


@app.post("/api/tab/release")
def tab_release():
    tab = (request.get_json(silent=True) or {}).get("tab") or ""
    if tab and tab == TAB_LOCK["owner"]:
        TAB_LOCK["owner"] = ""
        TAB_LOCK["beat"] = 0.0
        TAB_LOCK["closed"] = time.time()      # من هنا بتبدأ مدة الخمول
    return jsonify(ok=True)


@app.post("/internal/new-tab")
def internal_new_tab():
    """النسخة التانية من البرنامج (دوسة تانية على الأيقونة) بتطلب توكن جديد للتاب."""
    if not TAB_SECRET or request.headers.get("X-Wells-Secret") != TAB_SECRET:
        return jsonify(error="غير مصرح."), 401
    TAB_LOCK["claim"] = secrets.token_urlsafe(16)
    return jsonify(k=TAB_LOCK["claim"])


# عدّاد الطلبات الشغالة: البرنامج مايقفلش نفسه وهو بيحفظ أو بيزامن في نص الطلب
ACTIVE = {"n": 0}


@app.before_request
def _count_request_in():
    ACTIVE["n"] += 1


@app.teardown_request
def _count_request_out(exc=None):
    ACTIVE["n"] = max(0, ACTIVE["n"] - 1)


@app.before_request
def _tab_single():
    if not TAB_ON:
        return None
    p = request.path or "/"
    if (p.startswith("/api/tab/") or p.startswith("/api/sync/")
            or p.startswith("/static/") or p.startswith("/internal/")):
        return None
    if not (p.startswith("/api/") or p in ("/export.xlsx", "/backup.json", "/backup/restore")):
        return None
    tab = _tab_of(request)
    if tab and tab == TAB_LOCK["owner"] and _tab_alive():
        return None
    return jsonify(error=TAB_MSG, tab_locked=True), 403


@app.after_request
def _tab_guard_script(resp):
    """كل صفحة بتاخد حارس التاب قبل أي سكربت تاني، عشان تاب غلط مايشوفش بيانات خالص."""
    try:
        if TAB_ON and resp.mimetype == "text/html" and not resp.direct_passthrough:
            data = resp.get_data()
            if b"tablock.js" not in data and b"<head>" in data:
                resp.set_data(data.replace(b"<head>", b'<head><script src="/static/tablock.js"></script>', 1))
    except Exception:  # noqa: BLE001
        pass
    return resp


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", 5000)), debug=False)
