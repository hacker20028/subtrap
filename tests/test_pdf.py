"""PDF statements. Every statement here is fictional: invented merchants' amounts, no real accounts."""
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest import mock

from subtrap.pdf import load_pdf, parse_text

US_CARD = """\
                         FICTIONAL CARD CO.        Statement closing date 01/22/2027
Account ending 0000

Trans   Post    Description                                   Amount
Date    Date
12/05   12/06   NETFLIX.COM LOS GATOS CA                        15.49
12/09   12/10   PAYMENT THANK YOU                              500.00-
12/14   12/15   CORNER BAKERY 4411 PORTLAND ME                   8.75
01/05   01/06   NETFLIX.COM LOS GATOS CA                        15.49
01/07   01/08   REFUND STORE CREDIT                             20.00 CR
"""

INDIAN_BANK = """\
                    FICTIONAL BANK LTD          Statement of account
  Account No : XXXXXXXX0000         Currency : INR      Period : 01/12/2026 to 31/01/2027

  Txn Date     Narration                              Withdrawal (Dr)    Deposit (Cr)        Balance
  03/12/2026   UPI/634512345678/SPOTIFY INDIA/spoti           119.00                         24,881.00
               fy@icici/Payment
  05/12/2026   NEFT CR-SALARY FICTIONAL PVT LTD                              85,000.00      1,09,881.00
  03/01/2027   UPI/634598765432/SPOTIFY INDIA/spoti           119.00                       1,09,762.00
  15/01/2027   ACH D- FICTIONAL HOME LOAN EMI                22,500.00                         87,262.00
"""

UK_BANK = """\
Fictional Building Society                      Statement 1 Jan 2027 to 31 Jan 2027

Date          Description                          Paid out        Paid in        Balance
02 Jan 2027   BALANCE BROUGHT FORWARD                                             1,200.00
04 Jan 2027   CARD PAYMENT TO GYM FICTION             24.99                       1,175.01
10 Jan 2027   FASTER PAYMENT FROM A FRIEND                            40.00       1,215.01
"""


class ParseText(unittest.TestCase):
    def test_us_card_without_years(self):
        info = {}
        got = parse_text(US_CARD, info=info)
        self.assertEqual([(t.day, t.description, t.amount) for t in got], [
            (date(2026, 12, 5), "NETFLIX.COM LOS GATOS CA", 15.49),
            (date(2026, 12, 14), "CORNER BAKERY 4411 PORTLAND ME", 8.75),
            (date(2027, 1, 5), "NETFLIX.COM LOS GATOS CA", 15.49),
        ])
        self.assertFalse(info["dayfirst"])

    def test_indian_withdrawal_column_and_wrapped_narration(self):
        info = {}
        got = parse_text(INDIAN_BANK, info=info)
        self.assertEqual(info["currency"], "INR")
        self.assertEqual([(t.day, t.amount) for t in got],
                         [(date(2026, 12, 3), 119.0), (date(2027, 1, 3), 119.0), (date(2027, 1, 15), 22500.0)])
        self.assertEqual(got[0].description, "UPI/634512345678/SPOTIFY INDIA/spoti fy@icici/Payment")
        self.assertNotIn("SALARY", " ".join(t.description for t in got))

    def test_uk_paid_out_column(self):
        got = parse_text(UK_BANK)
        self.assertEqual([(t.day, t.description, t.amount) for t in got],
                         [(date(2027, 1, 4), "CARD PAYMENT TO GYM FICTION", 24.99)])

    def test_reference_numbers_are_not_amounts(self):
        got = parse_text("01/05/2026  ORDER 123456 FICTION STORE  12.00\n")
        self.assertEqual(got[0].amount, 12.0)
        self.assertEqual(got[0].description, "ORDER 123456 FICTION STORE")

    def test_found_as_subscription(self):
        from subtrap.detect import detect

        subs = detect(parse_text(US_CARD), today=date(2027, 1, 22))
        self.assertEqual([s.name for s in subs], ["Netflix"])


class LoadPdf(unittest.TestCase):
    def test_missing_pdftotext_says_how_to_get_it(self):
        with mock.patch("subtrap.pdf.shutil.which", return_value=None):
            with self.assertRaisesRegex(ValueError, "poppler"):
                load_pdf("statement.pdf")

    @unittest.skipUnless(shutil.which("pdftotext") and shutil.which("soffice"), "needs pdftotext and LibreOffice")
    def test_real_pdf_end_to_end(self):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "fiction.txt"
            src.write_text(US_CARD, encoding="utf-8")
            subprocess.run(["soffice", "--headless", "--convert-to", "pdf", "--outdir", d, str(src)],
                           capture_output=True, timeout=120, check=True)
            pdf = Path(d) / "fiction.pdf"
            self.assertEqual(len(load_pdf(pdf)), 3)
            out = subprocess.run([sys.executable, "-m", "subtrap", str(pdf)], capture_output=True, text=True, check=True)
            self.assertIn("Netflix", out.stdout)


if __name__ == "__main__":
    unittest.main()
