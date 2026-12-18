import os
import tempfile
import unittest
from datetime import date

from subtrap import detect, load_csv
from subtrap.io import parse_amount, parse_date
from subtrap.merchants import normalize
from subtrap.money import fmt, guess_currency

HERE = os.path.dirname(__file__)
HDFC = os.path.join(HERE, "..", "examples", "sample_hdfc_india.csv")


def _csv(text):
    f = tempfile.NamedTemporaryFile("w", suffix=".csv", delete=False, encoding="utf-8")
    f.write(text)
    f.close()
    return f.name


class Amounts(unittest.TestCase):
    def test_formats(self):
        cases = {
            "Rs.199.00": 199.0, "Rs. 1,499": 1499.0, "₹1,23,456.78": 123456.78, "INR 499": 499.0,
            "1.234,56 €": 1234.56, "12,99": 12.99, "1,234": 1234.0, "£9.99": 9.99, "$1,234.50": 1234.5,
            "1 234,56": 1234.56, "499.00 Dr": -499.0, "499.00 Cr": 499.0, "(9.99)": -9.99, "-15.00": -15.0,
            "¥1,200": 1200.0, "": None, "-": None,
        }
        for raw, want in cases.items():
            self.assertEqual(parse_amount(raw), want, raw)


class Dates(unittest.TestCase):
    def test_indian_and_european_dates(self):
        self.assertEqual(parse_date("05-Jan-2026"), date(2026, 1, 5))
        self.assertEqual(parse_date("05 Jan 26"), date(2026, 1, 5))
        self.assertEqual(parse_date("03/04/26", dayfirst=True), date(2026, 4, 3))
        self.assertEqual(parse_date("03.04.2026", dayfirst=True), date(2026, 4, 3))
        self.assertEqual(parse_date("03/04/2026"), date(2026, 3, 4))


class Currency(unittest.TestCase):
    def test_guess(self):
        self.assertEqual(guess_currency(["Withdrawal Amount (INR )", "120.00"]), "INR")
        self.assertEqual(guess_currency(["Closing Balance", "1,24,351.00"]), "INR")
        self.assertEqual(guess_currency(["Betrag", "12,99 €"]), "EUR")
        self.assertEqual(guess_currency(["Amount", "12.99"]), "")

    def test_format(self):
        self.assertEqual(fmt(123456.5, "INR"), "₹1,23,456.50")
        self.assertEqual(fmt(12345678, "INR"), "₹1,23,45,678.00")
        self.assertEqual(fmt(1234.5, "EUR"), "€1,234.50")
        self.assertEqual(fmt(1200, "JPY"), "¥1,200")
        self.assertEqual(fmt(9.5, "XYZ"), "XYZ 9.50")
        self.assertEqual(fmt(9.5), "9.50")


class IndianBanks(unittest.TestCase):
    def test_hdfc_export_with_preamble(self):
        info = {}
        subs = {s.name: s for s in detect(load_csv(HDFC, info=info), today=date(2026, 4, 30))}
        self.assertEqual(info["currency"], "INR")
        self.assertTrue(info["dayfirst"])
        self.assertEqual(set(subs), {"Netflix", "Spotify", "Cult.fit"})
        self.assertEqual(subs["Netflix"].yearly_cost, 7788.0)

    def test_salary_credit_is_ignored(self):
        self.assertFalse(any(t.amount == 85000 for t in load_csv(HDFC)))

    def test_icici_style_columns(self):
        path = _csv(
            "S No.,Value Date,Transaction Date,Cheque Number,Transaction Remarks,"
            "Withdrawal Amount (INR ),Deposit Amount (INR ),Balance (INR )\n"
            + "".join(f"{i},05/0{i}/2026,05/0{i}/2026,-,BIL/ONL/0001/YOUTUBE PREMIUM/GOOGLE,129.00,0.00,5000.00\n"
                      for i in (1, 2, 3)))
        info = {}
        subs = detect(load_csv(path, info=info), today=date(2026, 3, 20))
        self.assertEqual([s.name for s in subs], ["YouTube Premium"])
        self.assertEqual(info["currency"], "INR")

    def test_single_amount_with_dr_cr_column(self):
        path = _csv("Txn Date,Description,Amount,Dr / Cr\n"
                    + "".join(f"1{m} Jan 2026,ZEE5 SUBSCRIPTION,99.00,DR\n".replace("Jan", mon)
                              for m, mon in ((0, "Jan"), (1, "Feb"), (2, "Mar")))
                    + "15 Jan 2026,REFUND,500.00,CR\n")
        txns = load_csv(path)
        self.assertEqual(len(txns), 3)
        self.assertEqual({t.amount for t in txns}, {99.0})

    def test_upi_payee_names_are_cleaned(self):
        n = normalize("UPI-RAHUL KUMAR-rahul.k@okaxis-UTIB0001234-612345678901-RENT")
        self.assertNotIn("okaxis", n.lower())
        self.assertNotIn("upi", n.lower())


class Europe(unittest.TestCase):
    def test_semicolon_csv_with_comma_decimals(self):
        path = _csv("Buchungstag;Beschreibung;Betrag\n"
                    "Date;Description;Amount\n"
                    "05.01.2026;NETFLIX.COM;-12,99 €\n05.02.2026;NETFLIX.COM;-12,99 €\n05.03.2026;NETFLIX.COM;-12,99 €\n")
        info = {}
        subs = detect(load_csv(path, info=info), today=date(2026, 3, 20))
        self.assertEqual(subs[0].name, "Netflix")
        self.assertEqual(subs[0].amount, 12.99)
        self.assertEqual(info["currency"], "EUR")


if __name__ == "__main__":
    unittest.main()
