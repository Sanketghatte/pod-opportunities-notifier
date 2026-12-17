"""Unit tests for formatting, state diffing, configuration, and check logic."""

from __future__ import annotations

import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import monitor
from pod_notifier.config import Settings, load_settings, validate_email_settings
from pod_notifier.formatter import (
    build_alert_email,
    format_indian_number,
    format_ist_datetime,
    summarize_position,
)
from pod_notifier.state import (
    find_new_opportunities,
    load_state,
    load_state_store,
    mark_seen,
    save_state,
    save_state_store,
)


SAMPLE_ITEMS = [
    {
        "objectToken": "7G8LsCC",
        "token": "tok1",
        "title": "Internship & PPO Placement Drive  (On the Basis Of Performance)",
        "companyName": "Indifly Ventures Private Limited",
        "industry": "IT Product & Services",
        "createdAt": "2026-12-14T11:33:21.744833",
        "eventCloseDateTime": "2026-12-15T10:30:00",
        "locations": ["Pune, Maharashtra, India"],
        "isEligible": False,
        "positions": [
            {
                "title": "AI Engineer Intern",
                "type": 2,
                "package": 400000,
                "packageMax": 450000,
                "stipend": 20000,
                "stipendMax": 20000,
                "duration": {"days": 0, "weeks": 0, "months": 6},
                "showCtcToStudents": True,
                "showStipendToStudents": True,
            }
        ],
    },
    {
        "objectToken": "7cMEzCC",
        "token": "tok2",
        "title": "Job Opportunity",
        "companyName": "Zensar",
        "industry": None,
        "createdAt": "2026-12-14T08:25:51.608619",
        "eventCloseDateTime": "2026-12-15T06:30:00",
        "locations": ["Pune, Maharashtra, India"],
        "isEligible": False,
        "positions": [
            {
                "title": "Jr Software Engineer",
                "type": 1,
                "package": 400000,
                "packageMax": 400000,
                "duration": {"days": 0, "weeks": 0, "months": 0},
                "showCtcToStudents": True,
            }
        ],
    },
]


class FormatterTests(unittest.TestCase):
    def test_format_indian_number(self) -> None:
        self.assertEqual(format_indian_number(400000), "4,00,000")
        self.assertEqual(format_indian_number(20000), "20,000")
        self.assertEqual(format_indian_number(12345678), "1,23,45,678")
        self.assertEqual(format_indian_number(500), "500")

    def test_format_ist_datetime_converts_utc_to_ist(self) -> None:
        self.assertEqual(format_ist_datetime("2026-12-15T10:30:00"), "15 Dec, 2026 - 04:00 PM IST")
        self.assertEqual(format_ist_datetime("2026-12-15T06:30:00"), "15 Dec, 2026 - 12:00 PM IST")
        self.assertIsNone(format_ist_datetime(None))

    def test_summarize_position_all_types(self) -> None:
        pos2 = summarize_position(SAMPLE_ITEMS[0]["positions"][0])
        self.assertEqual(pos2["role"], "AI Engineer Intern")
        self.assertEqual(pos2["type"], "Internship + Full-Time")
        self.assertIn("CTC: INR 4,00,000 - INR 4,50,000", pos2["details"])
        self.assertIn("Stipend: INR 20,000", pos2["details"])
        self.assertIn("Duration: 6 months", pos2["details"])

        intern_only = summarize_position(
            {
                "title": "Intern",
                "type": 3,
                "package": 15000,
                "packageMax": 15000,
                "duration": {"days": 0, "weeks": 0, "months": 3},
                "showStipendToStudents": True,
            }
        )
        self.assertEqual(intern_only["type"], "Internship")
        self.assertIn("Stipend: INR 15,000", intern_only["details"])
        self.assertIn("Duration: 3 months", intern_only["details"])

    def test_build_alert_email_escapes_html_and_links_detail(self) -> None:
        xss_item = dict(SAMPLE_ITEMS[0])
        xss_item["companyName"] = "Acme <Tech> & Co"
        subject, text_body, html_body = build_alert_email(
            [xss_item],
            "https://mitadt.pod.ai/d/OokXlQ/opportunities/",
            "https://mitadt.pod.ai/d/OokXlQ/opportunities/?eligibilityType=2",
        )
        self.assertIn("Acme <Tech> & Co", subject)
        self.assertIn("https://mitadt.pod.ai/d/OokXlQ/opportunities/7G8LsCC/", text_body)
        self.assertIn("Acme &lt;Tech&gt; &amp; Co", html_body)
        self.assertNotIn("<Tech>", html_body)


class StateAndCheckTests(unittest.TestCase):
    def test_state_roundtrip_and_diff(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            state_path = Path(tmp) / "seen.json"
            state = load_state(state_path)
            self.assertFalse(state["initialized"])

            mark_seen(state, [SAMPLE_ITEMS[1]], "2026-12-17T09:00:00+00:00")
            save_state(state_path, state)

            reloaded = load_state(state_path)
            self.assertTrue(reloaded["initialized"])
            new_items = find_new_opportunities(SAMPLE_ITEMS, reloaded)
            self.assertEqual(len(new_items), 1)
            self.assertEqual(new_items[0]["objectToken"], "7G8LsCC")

    def test_handle_check_baseline_then_new_alert(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = Settings(
                pod_portal_url="https://mitadt.pod.ai/d/OokXlQ/opportunities/?eligibilityType=2",
                opportunities_base_url="https://mitadt.pod.ai/d/OokXlQ/opportunities/",
                browser_channel="msedge",
                smtp_host="smtp.gmail.com",
                smtp_port=465,
                smtp_user="student@example.com",
                smtp_password="abcdefghijklmnop",
                email_to=["student@example.com"],
                pod_email="",
                pod_password="",
                check_interval_minutes=15,
                profile_dir=root / "profile",
                state_file=root / "seen.json",
                log_file=root / "notifier.log",
            )

            sent_emails: list[tuple[str, str]] = []

            def fake_send(_settings: Settings, subject: str, text_body: str, _html: str) -> None:
                sent_emails.append((subject, text_body))

            # First run establishes baseline without emailing
            with (
                patch("monitor.fetch_not_eligible_opportunities", return_value=[SAMPLE_ITEMS[1]]),
                patch("monitor.send_email", side_effect=fake_send),
            ):
                rc1 = monitor.handle_check(settings)
            self.assertEqual(rc1, 0)
            self.assertEqual(sent_emails, [])

            # Second run detects newly arrived company and emails it
            with (
                patch("monitor.fetch_not_eligible_opportunities", return_value=SAMPLE_ITEMS),
                patch("monitor.send_email", side_effect=fake_send),
            ):
                rc2 = monitor.handle_check(settings)
            self.assertEqual(rc2, 0)
            self.assertEqual(len(sent_emails), 1)
            self.assertIn("Indifly Ventures Private Limited", sent_emails[0][0])

            # Third run sees nothing new and does not re-email
            with (
                patch("monitor.fetch_not_eligible_opportunities", return_value=SAMPLE_ITEMS),
                patch("monitor.send_email", side_effect=fake_send),
            ):
                rc3 = monitor.handle_check(settings)
            self.assertEqual(rc3, 0)
            self.assertEqual(len(sent_emails), 1)

    def test_validate_email_settings_rejects_placeholders(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text("SMTP_USER=your_email@gmail.com\nSMTP_PASSWORD=\n", encoding="utf-8")
            settings = load_settings(env_file)
            with self.assertRaises(ValueError):
                validate_email_settings(settings)

    def test_gmail_app_password_strips_spaces(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".env"
            env_file.write_text(
                "SMTP_HOST=smtp.gmail.com\nSMTP_USER=student@gmail.com\nSMTP_PASSWORD=abcd efgh ijkl mnop\n",
                encoding="utf-8",
            )
            with patch.dict("os.environ", {}, clear=True):
                settings = load_settings(env_file)
            self.assertEqual(settings.smtp_password, "abcdefghijklmnop")

    def test_gist_state_store_roundtrip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            settings = Settings(
                pod_portal_url="https://mitadt.pod.ai/d/OokXlQ/opportunities/?eligibilityType=2",
                opportunities_base_url="https://mitadt.pod.ai/d/OokXlQ/opportunities/",
                browser_channel="",
                smtp_host="smtp.gmail.com",
                smtp_port=465,
                smtp_user="student@example.com",
                smtp_password="abcdefghijklmnop",
                email_to=["student@example.com"],
                pod_email="student@example.com",
                pod_password="secret",
                check_interval_minutes=15,
                profile_dir=root / "profile",
                state_file=root / "seen.json",
                log_file=root / "notifier.log",
                gist_id="abc123",
                gist_token="ghp_test",
            )

            stored_content = json.dumps(
                {
                    "initialized": True,
                    "seen": {"7cMEzCC": {"companyName": "Zensar"}},
                    "sessionAlertSent": False,
                    "lastCheckedAt": "2026-12-17T09:00:00+00:00",
                }
            )

            class FakeResp(io.BytesIO):
                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            def fake_urlopen(req, timeout=20):
                if req.get_method() == "GET":
                    body = {"files": {"seen_opportunities.json": {"content": stored_content}}}
                    return FakeResp(json.dumps(body).encode("utf-8"))
                self.assertEqual(req.get_method(), "PATCH")
                sent = json.loads(req.data.decode("utf-8"))
                self.assertIn("seen_opportunities.json", sent["files"])
                return FakeResp(b"{}")

            with patch("pod_notifier.state.urllib.request.urlopen", side_effect=fake_urlopen):
                loaded = load_state_store(settings)
                self.assertTrue(loaded["initialized"])
                self.assertIn("7cMEzCC", loaded["seen"])
                save_state_store(settings, loaded)


if __name__ == "__main__":
    unittest.main()
