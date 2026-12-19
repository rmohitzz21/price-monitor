from datetime import date, datetime, timedelta
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from sqlalchemy import create_engine, select
from app import main, pilot, mailer
from app.monitor import baseline


class PilotTests(TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        engine = create_engine("sqlite:///" + Path(directory.name, "pilot.db").as_posix())
        self.addCleanup(engine.dispose)
        self.enterContext(patch.object(main, "engine", engine))
        main.metadata.create_all(engine)
        self.fetch = self.enterContext(patch.object(pilot, "collect"))
        self.config = {"SMTP_USER": "sender@example.com", "REPORT_TO": "review@example.com",
                       "SMTP_PASSWORD": "test"}
        self.enterContext(patch.object(mailer, "settings", return_value=self.config))
        self.smtp = self.enterContext(patch("app.mailer.smtplib.SMTP")).return_value
        self.start = date(2026, 12, 20)

    def run_at(self, minute, day=0):
        return pilot.tick(self.start, datetime(2026, 12, 20, 8, minute, tzinfo=pilot.IST)
                          + timedelta(days=day))

    def test_retry_one_and_send_once(self):
        offers = baseline()
        offers[7].update(error="Timeout", stock="Unknown", price=None)
        self.fetch.side_effect = [offers, [baseline()[7]]]
        self.assertEqual(self.run_at(0), "retry scheduled")
        self.assertEqual(self.run_at(1), "already checked")
        self.assertEqual(self.run_at(5), "accepted")
        self.fetch.assert_called_with({offers[7]["url"]})
        self.run_at(10)
        self.smtp.send_message.assert_called_once()
        mail = self.smtp.send_message.call_args.args[0]
        self.assertEqual(next(mail.iter_attachments()).get_payload(decode=True),
                         main.read(main.runs.c.xlsx, 1))
        self.assertIn("15/15", mail.get_body().get_content())
        self.assertEqual(self.run_at(0, 14), "outside schedule")

    def test_partial_and_safe_mail_retry(self):
        offers = baseline()
        offers[7].update(error="HTTP 503", stock="Unknown", price=None)
        self.fetch.side_effect = [offers, [offers[7]], [offers[7]]]
        self.run_at(0)
        self.run_at(5)
        self.smtp.login.side_effect = [TimeoutError(), None]
        self.assertEqual(self.run_at(10), "retry")
        self.assertEqual(self.run_at(15), "accepted")
        self.assertEqual(self.fetch.call_count, 3)
        self.assertIn("Partial", self.smtp.send_message.call_args.args[0]["Subject"])
        with main.engine.connect() as db:
            self.assertEqual(db.scalars(select(main.runs.c.id)).all(), [1])

    def test_missed_window_and_ambiguous_delivery(self):
        self.smtp.send_message.side_effect = TimeoutError()
        self.assertEqual(self.run_at(45), "uncertain")
        self.run_at(50)
        self.fetch.assert_not_called()
        self.smtp.send_message.assert_called_once()
        self.assertFalse(list(self.smtp.send_message.call_args.args[0].iter_attachments()))

    def test_block_and_disabled_email(self):
        offers = baseline()
        offers[0].update(error="HTTP 403", stock="Unknown", price=None)
        self.fetch.return_value = offers
        with patch.object(mailer, "settings", return_value=None):
            self.assertEqual(self.run_at(0, 13), "email disabled")
            self.run_at(5, 13)
        self.fetch.assert_called_once()
        self.smtp.send_message.assert_not_called()
