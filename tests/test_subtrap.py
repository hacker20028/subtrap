import os
import tempfile
import unittest
from datetime import date

from subtrap import detect, load_csv, overlaps
from subtrap.io import Txn
from subtrap.merchants import KINDS, KNOWN, normalize

HERE = os.path.dirname(__file__)
SAMPLE = os.path.join(HERE, "..", "examples", "sample.csv")


class Sample(unittest.TestCase):
    def setUp(self):
        self.subs = {s.name: s for s in detect(load_csv(SAMPLE), today=date(2026, 4, 20))}

    def test_finds_the_real_ones(self):
        for n in ["Netflix", "Spotify", "Planet Fitness", "Adobe", "Apple", "Dropbox"]:
            self.assertIn(n, self.subs)

    def test_groceries_and_gas_are_not_subscriptions(self):
        self.assertFalse([n for n in self.subs if "Whole" in n or "Shell" in n])

    def test_price_hike_flagged(self):
        self.assertTrue(any("price went up" in f for f in self.subs["Netflix"].flags))

    def test_trial_turned_paid(self):
        self.assertIn("trial turned paid", self.subs["Adobe"].flags)

    def test_yearly_cadence(self):
        self.assertEqual(self.subs["Dropbox"].cadence, "yearly")
        self.assertEqual(self.subs["Dropbox"].yearly_cost, 119.88)


class Parsing(unittest.TestCase):
    def _csv(self, text):
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        f.write(text)
        f.close()
        self.addCleanup(os.unlink, f.name)
        return f.name

    def test_debit_credit_columns(self):
        p = self._csv("Posted Date,Payee,Debit,Credit\n01/05/2026,HULU 877,7.99,\n01/06/2026,PAY,,100\n")
        t = load_csv(p)
        self.assertEqual(len(t), 1)
        self.assertEqual(t[0].amount, 7.99)

    def test_positive_charges_and_symbols(self):
        p = self._csv('Date,Description,Amount\n2026-01-01,HULU,"$7.99"\n2026-01-02,REFUND,"(5.00)"\n')
        t = load_csv(p, charges_negative=False)
        self.assertEqual([x.amount for x in t], [7.99])

    def test_normalize(self):
        self.assertEqual(normalize("NETFLIX.COM 866-579-7172 CA"), "Netflix")
        self.assertEqual(normalize("SQ *JOES COFFEE 4421"), normalize("SQ *JOES COFFEE 9982"))


class Merchants(unittest.TestCase):
    def test_new_services(self):
        for desc, name in [
            ("SLING TV LLC 888-388-6210 CO", "Sling TV"),
            ("SIRIUSXM.COM/ACCT 888-635-5144", "SiriusXM"),
            ("SXM*SIRIUSXM RADIO", "SiriusXM"),
            ("PANDORA*INTERNET RADIO", "Pandora"),
            ("DEEZER PREMIUM", "Deezer"),
            ("TIDAL.COM MUSIC", "Tidal"),
            ("INSTACART+ ANNUAL MEMBERSHIP", "Instacart+"),
            ("Kindle Unltd*2K4 888-802-3080", "Kindle Unlimited"),
            ("SKILLSHARE.COM", "Skillshare"),
            ("COURSERA.ORG", "Coursera"),
            ("PERPLEXITY AI INC", "Perplexity"),
        ]:
            self.assertEqual(normalize(desc), name, desc)

    def test_lookalikes_are_not_the_service(self):
        for desc, wrong in [
            ("OFFICEMAX.COM 800-283-7674", "Max"),
            ("CANVASPOP.COM", "Canva"),
            ("CANVAS PRINTS CO", "Canva"),
            ("INSTACART SAN FRANCISCO", "Instacart+"),  # an ordinary grocery order
            ("PANDORA JEWELRY BOSTON", "Pandora"),
        ]:
            self.assertNotEqual(normalize(desc), wrong, desc)

    def test_the_real_ones_still_match(self):
        self.assertEqual(normalize("HELP.MAX.COM NY"), "Max")
        self.assertEqual(normalize("CANVA* I04512-123 SYDNEY"), "Canva")
        self.assertEqual(normalize("CANVA.COM"), "Canva")

    def test_kinds_only_name_known_merchants(self):
        for names in KINDS.values():
            for n in names:
                self.assertIn(n, KNOWN)


class Stopped(unittest.TestCase):
    def test_looks_stopped(self):
        t = [Txn(date(2025, m, 1), "HULU", 7.99) for m in (1, 2, 3)]
        s = detect(t, today=date(2025, 12, 1))[0]
        self.assertIn("looks stopped", s.flags)


class Overlaps(unittest.TestCase):
    def _monthly(self, desc, amount, months=(1, 2, 3, 4)):
        return [Txn(date(2026, m, 3), desc, amount) for m in months]

    def test_two_streaming_services_flagged(self):
        t = self._monthly("NETFLIX.COM", 17.99) + self._monthly("HULU 877-824", 7.99) + self._monthly("SPOTIFY USA", 11.99)
        found = overlaps(detect(t, today=date(2026, 4, 10)))
        self.assertEqual(len(found), 1)
        k, group = found[0]
        self.assertEqual(k, "video streaming")
        self.assertEqual([s.name for s in group], ["Netflix", "Hulu"])

    def test_stopped_service_is_not_a_duplicate(self):
        t = self._monthly("DROPBOX*PLUS", 11.99, months=(1, 2, 3)) + self._monthly("GOOGLE ONE", 2.99, months=(7, 8, 9, 10))
        subs = detect(t, today=date(2026, 10, 10))
        self.assertEqual(overlaps(subs), [])

    def test_sample_has_no_overlap(self):
        self.assertEqual(overlaps(detect(load_csv(SAMPLE), today=date(2026, 4, 20))), [])


if __name__ == "__main__":
    unittest.main()


class NewMerchants(unittest.TestCase):
    def test_descriptors(self):
        from subtrap.merchants import KINDS, KNOWN, normalize
        for desc, name in [("CRUNCHYROLL*MEMBERSHIP", "Crunchyroll"), ("GITHUB, INC.", "GitHub"),
                           ("WMT PLUS NOV 2026", "Walmart+"), ("CALM.COM SAN FRANCISCO", "Calm"),
                           ("CALMING TEAS LLC", "Calming Teas")]:
            self.assertEqual(normalize(desc), name)


class FriendlyErrors(unittest.TestCase):
    def _run(self, *args):
        import subprocess, sys
        return subprocess.run([sys.executable, "-m", "subtrap", *args], capture_output=True, text=True)

    def test_unknown_columns_points_to_issue(self):
        import tempfile, os
        with tempfile.TemporaryDirectory() as d:
            p = os.path.join(d, "x.csv")
            open(p, "w").write("Foo,Bar\n1,2\n")
            r = self._run(p)
        self.assertEqual(r.returncode, 2)
        self.assertIn("issues/4", r.stderr)
        self.assertNotIn("Traceback", r.stderr)

    def test_missing_file(self):
        r = self._run("definitely-not-here.csv")
        self.assertEqual(r.returncode, 2)
        self.assertNotIn("Traceback", r.stderr)


class FoodOrders(unittest.TestCase):
    def test_ordinary_food_orders_are_not_memberships(self):
        txns = [Txn(date(2026, m, 5), "SWIGGY ORDER BANGALORE", a)
                for m, a in [(1, 312.0), (2, 189.5), (3, 455.0), (4, 220.0)]]
        names = [s.name for s in detect(txns, today=date(2026, 4, 20))]
        self.assertNotIn("Swiggy One", names)

    def test_swiggy_one_membership_is_found(self):
        txns = [Txn(date(2026, m, 5), "SWIGGY ONE MEMBERSHIP", 149.0) for m in (1, 2, 3, 4)]
        names = [s.name for s in detect(txns, today=date(2026, 4, 20))]
        self.assertIn("Swiggy One", names)


class ComingUp(unittest.TestCase):
    def test_cli_shows_renewals_due_soon(self):
        import contextlib
        import io
        from datetime import timedelta
        from subtrap.cli import main
        today = date.today()
        rows = ["Date,Description,Amount"]
        for k in (3, 2, 1, 0):
            rows.append(f"{today - timedelta(days=30 * k + 25):%Y-%m-%d},NETFLIX.COM,-15.49")
        f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False)
        f.write("\n".join(rows) + "\n")
        f.close()
        self.addCleanup(os.unlink, f.name)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main([f.name])
        self.assertIn("Coming up in the next 30 days", out.getvalue())
        self.assertIn("Netflix", out.getvalue().split("Coming up")[1])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main([f.name, "--json"])
        import json
        self.assertTrue(json.loads(out.getvalue())[0]["next"])


class BillingUmbrellas(unittest.TestCase):
    """Microsoft, Apple and Amazon bill other services under their own name."""

    def test_specific_service_wins_over_the_biller(self):
        cases = {
            "MSFT*XBOX GAME PASS": "Xbox Game Pass",
            "MICROSOFT*XBOX GAME PASS ULT": "Xbox Game Pass",
            "APPLE.COM/BILL ICLOUD": "iCloud",
            "AMAZON PRIME*AUDIBLE": "Audible",
        }
        for desc, name in cases.items():
            self.assertEqual(normalize(desc), name, desc)

    def test_biller_alone_still_matches(self):
        self.assertEqual(normalize("Microsoft*Microsoft 365 P"), "Microsoft 365")
        self.assertEqual(normalize("MSFT * E0400ABC"), "Microsoft 365")
        self.assertEqual(normalize("APPLE.COM/BILL 866-712-7753"), "Apple")
        self.assertEqual(normalize("AMAZON PRIME*2K4LM"), "Amazon Prime")

    def test_game_pass_is_not_counted_as_cloud_storage(self):
        txns = [Txn(date(2026, m, 3), "MSFT*XBOX GAME PASS", 16.99) for m in range(1, 5)]
        txns += [Txn(date(2026, m, 5), "GOOGLE *Google One", 1.99) for m in range(1, 5)]
        self.assertEqual(overlaps(detect(txns, today=date(2026, 4, 10))), [])


class IgnoreTest(unittest.TestCase):
    def _run(self, *extra):
        import contextlib
        import io
        import json
        from subtrap.cli import main
        here = os.path.dirname(__file__)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main([os.path.join(here, "..", "examples", "sample.csv"), "--json", *extra])
        return [s["name"] for s in json.loads(out.getvalue())]

    def test_ignore_drops_matching_names(self):
        names = self._run("--ignore", "planet", "--ignore", "ADOBE")
        self.assertNotIn("Planet Fitness", names)
        self.assertNotIn("Adobe", names)
        self.assertIn("Netflix", names)

    def test_ignore_leaves_totals_out(self):
        import contextlib
        import io
        from subtrap.cli import main
        here = os.path.dirname(__file__)
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main([os.path.join(here, "..", "examples", "sample.csv"), "--soon", "0", "--ignore", "adobe"])
        self.assertIn("found 5 active", out.getvalue())
        self.assertIn("815.40 a year", out.getvalue())


class ChargedTwice(unittest.TestCase):
    def _netflix(self, extra):
        t = [Txn(date(2026, m, 5), "NETFLIX.COM", 15.49) for m in (1, 2, 3, 4)]
        return {s.name: s for s in detect(t + extra, today=date(2026, 4, 20))}["Netflix"]

    def test_same_day_double_charge_is_flagged(self):
        s = self._netflix([Txn(date(2026, 3, 5), "NETFLIX.COM", 15.49)])
        self.assertIn("charged twice on 2026-03-05", s.flags)
        self.assertEqual(s.charges, 4)
        self.assertEqual(s.cadence, "monthly")

    def test_repeat_a_couple_of_days_later_is_flagged_and_keeps_cadence(self):
        s = self._netflix([Txn(date(2026, 2, 7), "NETFLIX.COM", 15.49)])
        self.assertIn("charged twice on 2026-02-07", s.flags)
        self.assertEqual(s.cadence, "monthly")

    def test_different_amount_same_day_is_not_a_double_charge(self):
        s = self._netflix([Txn(date(2026, 3, 5), "NETFLIX.COM", 4.00)])
        self.assertFalse([f for f in s.flags if "charged twice" in f])

    def test_billers_selling_many_things_are_not_flagged(self):
        t = [Txn(date(2026, m, 5), "APPLE.COM/BILL", 0.99) for m in (1, 2, 3, 4)]
        t.append(Txn(date(2026, 3, 5), "APPLE.COM/BILL", 0.99))
        s = {x.name: x for x in detect(t, today=date(2026, 4, 20))}["Apple"]
        self.assertFalse([f for f in s.flags if "charged twice" in f])

    def test_sample_has_no_double_charges(self):
        for s in detect(load_csv(SAMPLE), today=date(2026, 4, 20)):
            self.assertFalse([f for f in s.flags if "charged twice" in f], s.name)
