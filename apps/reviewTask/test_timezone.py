from datetime import datetime, timezone

from django.test import SimpleTestCase

from .views import _format_datetime


class ReportTimezoneTests(SimpleTestCase):
    def test_report_datetime_uses_costa_rica_time(self):
        value = datetime(2026, 12, 18, 18, 0, tzinfo=timezone.utc)

        self.assertEqual(_format_datetime(value), "2026-12-18 12:00")
