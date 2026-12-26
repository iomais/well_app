"""اختبارات إغلاق البرنامج لما مفيش تاب مفتوح.

البرنامج كان بيفضل شغال للأبد بعد ما التاب يتقفل، فملف wells.exe يبقى ماسك
وماينفعش يتستبدل بنسخة جديدة. الاختبارات دي بتتأكد من قرار الخروج ومن التنضيف.
"""
import importlib.util
import pathlib
import sys
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

spec = importlib.util.spec_from_file_location("wells_desktop", ROOT / "desktop.py")
dx = importlib.util.module_from_spec(spec)
sys.modules["wells_desktop"] = dx
spec.loader.exec_module(dx)


class FakeApp:
    def __init__(self, beat=0.0, closed=0.0, active=0):
        self.TAB_LOCK = {"owner": "", "beat": beat, "last": "", "closed": closed}
        self.ACTIVE = {"n": active}


class IdleExitTest(unittest.TestCase):
    def test_timeout_is_between_three_and_five_minutes(self):
        self.assertGreaterEqual(dx.IDLE_EXIT, 180)
        self.assertLessEqual(dx.IDLE_EXIT, 300)

    def test_a_beating_tab_keeps_the_program_open(self):
        now = 1_000_000.0
        self.assertFalse(dx.should_exit(now, now))            # نبض دلوقتي
        self.assertFalse(dx.should_exit(now, now - 299))      # لسه جوه المدة
        self.assertTrue(dx.should_exit(now, now - 300))       # عدت المدة
        self.assertTrue(dx.should_exit(now, now - 5000))      # مفيش حد خالص

    def test_a_running_request_is_never_cut(self):
        now = 1_000_000.0
        self.assertFalse(dx.should_exit(now, now - 99999, active=1))
        self.assertFalse(dx.should_exit(now, now - 99999, active=7))

    def test_last_activity_takes_the_newest_signal(self):
        started = 500.0
        # مفيش نبض ولا إغلاق: البداية
        self.assertEqual(dx.last_activity(FakeApp(), started), 500.0)
        # نبض أحدث من البداية
        self.assertEqual(dx.last_activity(FakeApp(beat=900.0), started), 900.0)
        # التاب قفل بعد آخر نبض: لحظة الإغلاق هي الأحدث
        self.assertEqual(dx.last_activity(FakeApp(beat=900.0, closed=950.0), started), 950.0)
        # نبض قديم قبل البداية (نسخة اتفتحت من جديد) مايرجّعش الوقت لورا
        self.assertEqual(dx.last_activity(FakeApp(beat=100.0), started), 500.0)

    def test_state_files_are_cleared_on_exit(self):
        with tempfile.TemporaryDirectory() as d:
            port = pathlib.Path(d) / ".port"
            secret = pathlib.Path(d) / ".secret"
            port.write_text("8000", encoding="utf-8")
            secret.write_text("s", encoding="utf-8")
            self.assertEqual(dx.clear_state(port_file=port, secret_file=secret), 2)
            self.assertFalse(port.exists())
            self.assertFalse(secret.exists())
            # تاني مرة: مفيش ملفات، مش خطأ
            self.assertEqual(dx.clear_state(port_file=port, secret_file=secret), 0)

    def test_a_missing_state_file_does_not_break_the_exit(self):
        with tempfile.TemporaryDirectory() as d:
            port = pathlib.Path(d) / ".port"
            secret = pathlib.Path(d) / ".secret"
            port.write_text("8000", encoding="utf-8")
            self.assertEqual(dx.clear_state(port_file=port, secret_file=secret), 1)


if __name__ == "__main__":
    unittest.main()
