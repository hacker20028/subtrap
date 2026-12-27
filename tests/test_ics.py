import unittest
from datetime import date

from subtrap.detect import Subscription
from subtrap.ics import next_renewal, render_ics


class Ics(unittest.TestCase):
    def test_reminder_before_next_renewal(self):
        s = Subscription("Netflix", "monthly", 15.49, 185.88, 3, date(2026, 1, 5), date(2026, 3, 5), "https://x")
        self.assertEqual(next_renewal(s, date(2026, 3, 10)), date(2026, 4, 5))
        out = render_ics([s], date(2026, 3, 10))
        self.assertIn("DTSTART;VALUE=DATE:20260402", out)
        self.assertIn("Keep or cancel Netflix?", out)
        self.assertTrue(out.startswith("BEGIN:VCALENDAR\r\n"))

    def test_skips_stopped_and_escapes(self):
        a = Subscription("A, B; C", "yearly", 99, 99, 2, date(2025, 1, 1), date(2026, 1, 1))
        b = Subscription("Gone", "monthly", 5, 60, 3, date(2025, 1, 1), date(2025, 3, 1), flags=["looks stopped"])
        out = render_ics([a, b], date(2026, 2, 1))
        self.assertIn("A\\, B\\; C", out)
        self.assertNotIn("Gone", out)


class Upcoming(unittest.TestCase):
    def test_lists_renewals_inside_the_window_soonest_first(self):
        from subtrap.ics import upcoming
        a = Subscription("Netflix", "monthly", 15.49, 185.88, 3, date(2026, 1, 5), date(2026, 3, 5))
        b = Subscription("Spotify", "monthly", 11.99, 143.88, 3, date(2026, 1, 20), date(2026, 3, 20))
        c = Subscription("Dropbox", "yearly", 119.88, 119.88, 2, date(2025, 1, 1), date(2026, 1, 1))
        d = Subscription("Gone", "monthly", 5, 60, 3, date(2025, 1, 1), date(2025, 3, 1), flags=["looks stopped"])
        got = upcoming([a, b, c, d], date(2026, 3, 25), within=30)
        self.assertEqual([(s.name, when) for when, s in got],
                         [("Netflix", date(2026, 4, 5)), ("Spotify", date(2026, 4, 20))])

    def test_window_edge_is_inclusive(self):
        from subtrap.ics import upcoming
        a = Subscription("Netflix", "monthly", 15.49, 185.88, 3, date(2026, 1, 5), date(2026, 3, 5))
        self.assertEqual(len(upcoming([a], date(2026, 3, 5), within=31)), 1)
        self.assertEqual(upcoming([a], date(2026, 3, 5), within=30), [])


class NextRenewal(unittest.TestCase):
    def _next(self, cadence, last, today, first=None):
        return next_renewal(Subscription("X", cadence, 10, 120, 3, first or last, last), today)

    def test_monthly_keeps_its_billing_day_months_later(self):
        self.assertEqual(self._next("monthly", date(2026, 4, 3), date(2026, 12, 27)), date(2027, 1, 3))

    def test_billed_on_the_31st_uses_the_last_day_of_short_months(self):
        self.assertEqual(self._next("monthly", date(2026, 1, 31), date(2026, 2, 1)), date(2026, 2, 28))
        self.assertEqual(self._next("monthly", date(2026, 1, 31), date(2026, 3, 1)), date(2026, 3, 31))

    def test_last_charge_in_a_short_month_goes_back_to_the_31st(self):
        got = self._next("monthly", date(2026, 2, 28), date(2026, 3, 1), first=date(2025, 12, 31))
        self.assertEqual(got, date(2026, 3, 31))

    def test_quarterly_and_yearly_keep_the_date(self):
        self.assertEqual(self._next("quarterly", date(2026, 1, 15), date(2026, 12, 27)), date(2027, 1, 15))
        self.assertEqual(self._next("yearly", date(2023, 4, 12), date(2026, 1, 1)), date(2026, 4, 12))
        self.assertEqual(self._next("yearly", date(2024, 2, 29), date(2027, 6, 1)), date(2028, 2, 29))

    def test_weekly_still_counts_days(self):
        self.assertEqual(self._next("weekly", date(2026, 3, 2), date(2026, 3, 9)), date(2026, 3, 16))
