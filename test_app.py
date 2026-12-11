"""Automated verification tests for تيتا حبيبتنا."""

import os
import tempfile
import unittest
from datetime import date, timedelta

# Use a temporary database for tests before importing app
_tmp_dir = tempfile.mkdtemp()
os.environ["DATABASE_PATH"] = os.path.join(_tmp_dir, "test_teta.db")
os.environ["APP_PASSWORD"] = "Teta2027"

import app as app_module  # noqa: E402
import db  # noqa: E402
import verses  # noqa: E402


class TestTetaHabibetna(unittest.TestCase):
    def setUp(self):
        os.environ["SUPABASE_URL"] = ""
        os.environ["SUPABASE_KEY"] = ""
        db.reset_supabase_client()
        if os.path.exists(os.environ["DATABASE_PATH"]):
            os.remove(os.environ["DATABASE_PATH"])
        db.init_db()

    def test_daily_verses_change_each_day(self):
        d1 = date(2026, 12, 11)
        d2 = d1 + timedelta(days=1)
        v1 = verses.get_daily_verse(d1)
        v2 = verses.get_daily_verse(d2)
        self.assertNotEqual(v1, v2)
        self.assertTrue(len(v1[0]) > 5 and len(v1[1]) > 3)

    def test_interval_times_computation(self):
        times = db.compute_interval_times(3, 8, "08:00")
        self.assertEqual(times, ["00:00", "08:00", "16:00"])

        times2 = db.compute_interval_times(2, 12, "09:30")
        self.assertEqual(times2, ["09:30", "21:30"])

    def test_medicine_crud_and_no_duplicate_dose_logs(self):
        med_id = db.add_medicine(
            name="Panadol Extra",
            dosage_note="قرص بعد الأكل",
            schedule_type="interval",
            times_per_day=2,
            interval_hours=12,
            start_time="08:00",
            times=["08:00", "20:00"],
        )
        meds = db.list_medicines()
        self.assertEqual(len(meds), 1)
        self.assertEqual(meds[0]["name"], "Panadol Extra")

        today_str = "2026-12-11"
        sched = db.get_day_schedule(today_str)
        self.assertEqual(len(sched), 2)
        self.assertFalse(sched[0]["given"])

        # Mark given twice concurrently (idempotent, no duplicates)
        db.set_dose_given(med_id, today_str, "08:00", given=True, given_by="أندرو")
        db.set_dose_given(med_id, today_str, "08:00", given=True, given_by="ماما")

        sched_after = db.get_day_schedule(today_str)
        self.assertTrue(sched_after[0]["given"])
        with db.get_conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM dose_logs").fetchone()[0]
        self.assertEqual(count, 1)

        # Add a note to the same dose without duplicating row
        db.save_dose_note(med_id, today_str, "08:00", "أخذته مع كوب ماء")
        sched_noted = db.get_day_schedule(today_str)
        self.assertEqual(sched_noted[0]["note"], "أخذته مع كوب ماء")
        self.assertTrue(sched_noted[0]["given"])

        # Update medicine schedule
        db.update_medicine(
            med_id=med_id,
            name="Panadol Extra",
            dosage_note="قرصين",
            schedule_type="specific",
            times_per_day=1,
            interval_hours=24,
            start_time="09:00",
            times=["09:00"],
        )
        sched_updated = db.get_day_schedule(today_str)
        self.assertEqual(len(sched_updated), 1)
        self.assertEqual(sched_updated[0]["scheduled_time"], "09:00")

        # Delete medicine
        db.delete_medicine(med_id)
        self.assertEqual(len(db.list_medicines()), 0)
        self.assertEqual(len(db.get_day_schedule(today_str)), 0)

    def test_record_family_account(self):
        db.record_family_account("أندرو")
        db.record_family_account("أندرو")
        with db.get_conn() as conn:
            count = conn.execute("SELECT COUNT(*) FROM family_accounts").fetchone()[0]
        self.assertEqual(count, 1)

    def test_dash_server_serves_arabic_page(self):
        client = app_module.server.test_client()
        resp = client.get("/")
        self.assertEqual(resp.status_code, 200)
        html_body = resp.get_data(as_text=True)
        self.assertIn('lang="ar"', html_body)
        self.assertIn('dir="rtl"', html_body)
        self.assertIn("تيتا حبيبتنا", html_body)

    def test_vercel_entrypoint_serves_app_and_assets(self):
        from api.index import app as vercel_app

        client = vercel_app.test_client()
        self.assertEqual(client.get("/").status_code, 200)
        self.assertEqual(client.get("/_dash-layout").status_code, 200)
        css_resp = client.get("/assets/styles.css")
        self.assertEqual(css_resp.status_code, 200)
        self.assertIn("direction: rtl", css_resp.get_data(as_text=True))


if __name__ == "__main__":
    unittest.main()
