from __future__ import annotations

import unittest

from src.notifier import format_bootstrap_digest, format_job_alert


class TestTelegramNotifier(unittest.TestCase):
    def test_format_job_alert_escapes_html_and_includes_badges(self) -> None:
        record = {
            "id": "abc123",
            "title": "IT Support & Helpdesk <L1>",
            "company": "Bitdefender",
            "location": "Bucuresti",
            "workmode": "hybrid",
            "url": "https://example.com/apply?a=1&b=2",
            "source": "greenhouse:scbitdefendersrl",
            "sources": ["greenhouse:scbitdefendersrl", "peviitor.ro"],
            "salary": "7000-9000 RON",
            "profiles": {
                "personal": {
                    "score": 88,
                    "role_group_label": "IT Support & Service Desk",
                    "role_group_emoji": "🛠️",
                    "badges": ["🇪🇸 Spaniola"],
                }
            },
        }
        msg = format_job_alert(record, "personal")
        self.assertIn("IT Support &amp; Helpdesk &lt;L1&gt;", msg)
        self.assertIn("88%", msg)
        self.assertIn("Spaniola", msg)
        self.assertIn("7000-9000 RON", msg)
        self.assertIn("https://example.com/apply?a=1&amp;b=2", msg)

    def test_format_bootstrap_digest_caps_items_and_links_dashboard(self) -> None:
        records = [
            {
                "id": f"id-{i}",
                "title": f"Support Role {i}",
                "company": f"Comp {i}",
                "url": f"https://example.com/{i}",
                "profiles": {"personal": {"score": 50 + i, "badges": []}},
            }
            for i in range(15)
        ]
        msg = format_bootstrap_digest(
            records,
            {"id": "personal", "name": "IT Support & Data Center"},
            dashboard_url="https://xalvador61.github.io/job-radar/",
        )
        self.assertIn("15", msg)
        self.assertIn("8.", msg)
        self.assertNotIn("9.", msg)
        self.assertIn("https://xalvador61.github.io/job-radar/", msg)

    def test_resolve_bot_token_prefers_profile_secret_with_fallback(self) -> None:
        import os
        from src.notifier import TelegramNotifier

        notifier = TelegramNotifier(bot_token="default_tok", dry_run=True)
        ana_prof = {"id": "ana", "telegram": {"bot_token_env": "TELEGRAM_BOT_TOKEN_ANA_TEST"}}

        os.environ.pop("TELEGRAM_BOT_TOKEN_ANA_TEST", None)
        self.assertEqual(notifier.resolve_bot_token(ana_prof), "default_tok")

        os.environ["TELEGRAM_BOT_TOKEN_ANA_TEST"] = "ana_tok"
        try:
            self.assertEqual(notifier.resolve_bot_token(ana_prof), "ana_tok")
        finally:
            os.environ.pop("TELEGRAM_BOT_TOKEN_ANA_TEST", None)


if __name__ == "__main__":
    unittest.main()
