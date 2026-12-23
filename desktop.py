"""مدخل نسخة ويندوز (exe).

الفكرة: ملف واحد جواه بايثون و Flask و openpyxl، فمش محتاج أي تثبيت على الجهاز
ولا إنترنت. أول دوسة على الأيقونة بتشغّل السيرفر وتفتح المتصفح، وأي دوسة تانية
بتلاقي نسخة شغالة فبتطلب توكن تاب جديد من السيرفر الشغال وبتفتحه، من غير ما
تشغّل سيرفر تاني. الداتا (data/wells.db) بتفضل جنب الملف نفسه.
"""
import json
import os
import secrets
import socket
import sys
import threading
import time
import traceback
import urllib.request
import webbrowser


def base_dir():
    """مجلد الملف نفسه: مجلد الـexe في النسخة المجمّعة، ومجلد المشروع في التطوير."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


BASE = base_dir()
os.chdir(BASE)
if BASE not in sys.path:
    sys.path.insert(0, BASE)

DATA = os.path.join(BASE, "data")
PORT_FILE = os.path.join(DATA, ".port")
LOCK_FILE = os.path.join(DATA, ".running")
SECRET_FILE = os.path.join(DATA, ".secret")
LOG_FILE = os.path.join(DATA, "wells-exe.log")

os.makedirs(DATA, exist_ok=True)

# أسرار التشغيل: بتتولد كل مرة من أول وجديد، وبتفضل في العملية دي بس
TAB_SECRET = secrets.token_urlsafe(24)
TAB_CLAIM = secrets.token_urlsafe(16)
os.environ["WELLS_BASE"] = BASE
os.environ["WELLS_DB"] = os.path.join(DATA, "wells.db")
os.environ["WELLS_BACKEND"] = "sqlite"
os.environ["WELLS_TAB_SECRET"] = TAB_SECRET
os.environ["WELLS_TAB_CLAIM"] = TAB_CLAIM


def log(msg):
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(time.strftime("%Y-%m-%d %H:%M:%S ") + str(msg) + "\n")
    except OSError:
        pass


def take_lock():
    """قفل التشغيل: بيفضل مفتوح طول عمر النسخة الشغالة. None معناه فيه نسخة شغالة بالفعل."""
    f = None
    try:
        f = open(LOCK_FILE, "a+")
        if os.name == "nt":
            import msvcrt
            f.seek(0)
            f.write("x")
            f.flush()
            f.seek(0)
            msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(f.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        return f
    except OSError:
        if f is not None:
            try:
                f.close()
            except OSError:
                pass
        return None


def running_port():
    port = 8000
    try:
        with open(PORT_FILE, encoding="utf-8") as f:
            p = f.read().strip()
        if p.isdigit():
            port = int(p)
    except OSError:
        pass
    return port


def free_port(want=8000):
    """أول بورت فاضي ناحية 8000 (لو حد واخده على الجهاز)."""
    for p in [want] + list(range(want + 1, want + 21)):
        s = socket.socket()
        try:
            s.bind(("0.0.0.0", p))
            return p
        except OSError:
            continue
        finally:
            s.close()
    return want


def app_url(port, k=None):
    url = "http://127.0.0.1:%d" % port
    return url + ("/?k=" + k if k else "")


def ask_new_tab_token(port):
    """بنطلب من النسخة الشغالة توكن تاب جديد، عشان الدوسة التانية تفتح تاب واحد سليم."""
    try:
        with open(SECRET_FILE, encoding="utf-8") as f:
            secret = f.read().strip()
    except OSError:
        return None
    try:
        req = urllib.request.Request(
            "http://127.0.0.1:%d/internal/new-tab" % port, data=b"{}", method="POST",
            headers={"Content-Type": "application/json", "X-Wells-Secret": secret})
        with urllib.request.urlopen(req, timeout=3) as r:
            return (json.loads(r.read().decode("utf-8")) or {}).get("k")
    except Exception:  # noqa: BLE001
        return None


def open_when_ready(port, k):
    """بيفتح المتصفح أول ما السيرفر يبقى شغال فعلًا، مش قبلها."""
    def go():
        url = app_url(port, k)
        end = time.time() + 40
        while time.time() < end:
            s = socket.socket()
            s.settimeout(0.5)
            try:
                s.connect(("127.0.0.1", port))
                s.close()
                webbrowser.open(url)
                return
            except OSError:
                time.sleep(0.2)
            finally:
                try:
                    s.close()
                except OSError:
                    pass
        webbrowser.open(url)

    threading.Thread(target=go, daemon=True).start()


def selftest():
    """تشغيل تجريبي للملف المجمّع: بياخد تاب، بيقرأ الصفحات والـAPI، وبيحفظ النتيجة في data/selftest.txt."""
    port = free_port(8100)
    import app as webapp

    threading.Thread(
        target=lambda: webapp.app.run(host="127.0.0.1", port=port, debug=False, use_reloader=False),
        daemon=True,
    ).start()

    def call(path, data=None, headers=None, timeout=3):
        url = "http://127.0.0.1:%d%s" % (port, path)
        req = urllib.request.Request(url, data=json.dumps(data or {}).encode("utf-8") if data is not None else None,
                                     headers=dict({"Content-Type": "application/json"}, **(headers or {})))
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return r.status, r.read()

    out, ok = [], True
    tab = None
    for i in range(80):
        try:
            _, body = call("/api/tab/claim", {"k": TAB_CLAIM})
            tab = (json.loads(body.decode("utf-8")) or {}).get("tab")
            break
        except Exception as e:  # noqa: BLE001
            if i == 79:
                ok = False
                out.append("claim FAILED %r" % (e,))
            else:
                time.sleep(0.25)

    pages = ("/", "/inventory", "/waitlist", "/map", "/api/wells", "/export.xlsx")
    for path in pages:
        line = path
        try:
            status, body = call(path, headers={"X-Wells-Tab": tab or ""})
            line += " %d %d bytes" % (status, len(body))
            if path == "/api/wells":
                line += " wells=%d" % len(json.loads(body.decode("utf-8")))
        except Exception as e:  # noqa: BLE001
            ok = False
            line += " FAILED %r" % (e,)
        out.append(line)

    # لازم يتقفل: أي تاب تاني من غير توكن مابيوصلش للبيانات
    try:
        call("/api/wells")
        ok = False
        out.append("gate FAILED: /api/wells answered without a tab token")
    except Exception as e:  # noqa: BLE001
        out.append("gate ok (blocked without token: %s)" % getattr(e, "code", e))

    try:
        with open(os.path.join(DATA, "selftest.txt"), "w", encoding="utf-8") as f:
            f.write("\n".join(out) + "\n")
    except OSError:
        pass
    return 0 if ok else 1


def main():
    if "--selftest" in sys.argv:
        return selftest()

    lock = take_lock()
    if lock is None:
        # نسخة شغالة بالفعل: مفيش سيرفر تاني، بنفتح تاب على نفس البرنامج
        port = running_port()
        k = ask_new_tab_token(port)
        log("second launch — opening %s" % app_url(port, k))
        try:
            webbrowser.open(app_url(port, k))
        except Exception:  # noqa: BLE001
            pass
        return 0

    port = free_port()
    try:
        with open(PORT_FILE, "w", encoding="utf-8") as f:
            f.write(str(port))
        with open(SECRET_FILE, "w", encoding="utf-8") as f:
            f.write(TAB_SECRET)
        try:
            os.chmod(SECRET_FILE, 0o600)
        except OSError:
            pass
    except OSError:
        pass

    open_when_ready(port, TAB_CLAIM)
    import app as webapp  # noqa: E402  (بعد ضبط مسارات الداتا والأسرار فوق)

    log("started on port %d, base=%s" % (port, BASE))
    webapp.app.run(host="0.0.0.0", port=port, debug=False, threaded=True)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:  # noqa: BLE001
        log("FATAL\n" + traceback.format_exc())
        try:
            import ctypes

            ctypes.windll.user32.MessageBoxW(
                None, "تعذّر تشغيل البرنامج. التفاصيل في data\\wells-exe.log",
                "آبار مؤسسة أمة واحدة", 0x10)
        except Exception:  # noqa: BLE001
            pass
        sys.exit(1)
