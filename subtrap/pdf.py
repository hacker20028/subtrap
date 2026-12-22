"""Read PDF statements.

subtrap has no Python dependencies, so the PDF is turned into text by poppler's `pdftotext -layout`
(already installed on most Linux machines; `brew install poppler` on a Mac, `choco install poppler` on
Windows). The layout text keeps the table's columns lined up, which is what the parser below reads.
"""
import re
import shutil
import subprocess
from datetime import date

from .io import Txn, _looks_dayfirst, parse_amount, parse_date
from .money import guess_currency

_MON = r"(?:jan|feb|mar|apr|may|jun|jul|aug|sep|sept|oct|nov|dec)[a-z]*\.?"
_DATE = (r"(?:\d{4}[-/.]\d{1,2}[-/.]\d{1,2}"  # 2026-01-31
         r"|\d{1,2}[-/.]\d{1,2}(?:[-/.]\d{2,4})?"  # 31/01/2026, 01/31/26, 01/31
         r"|\d{1,2}[ -]" + _MON + r"(?:[ -,]+\d{2,4})?"  # 31 Jan 2026, 31-Jan-26, 31 Jan
         r"|" + _MON + r" \d{1,2}(?:,? \d{4})?)")  # Jan 31, 2026, Jan 31
_LEAD = re.compile(r"^\s*(" + _DATE + r")(?:\s+(" + _DATE + r"))?\s+(?=\S)", re.I)
# An amount always has two decimals, so reference numbers and card digits are never read as money.
_AMT = re.compile(r"(?<![\w.,])(?:-\s?)?\(?(?:[₹$€£]|rs\.?|inr)?\s?-?\d{1,3}(?:[,.']?\d{2,3})*[.,]\d{2}\)?"
                  r"(?:\s?(?:cr|dr)\b\.?|-)?(?![\w.,])", re.I)
_COLS = {
    "debit": r"debits?|withdrawals?|withdrawal amt|money out|paid out|dr",
    "credit": r"credits?|deposits?|deposit amt|money in|paid in|cr",
    "balance": r"balance|closing balance",
    "amount": r"amount|amount \([^)]*\)",
}


def _columns(line):
    """{kind: end position} for a table header line, or None if the line isn't one."""
    found = {}
    for kind, words in _COLS.items():
        for m in re.finditer(r"(?<![a-z])(?:" + words + r")(?![a-z])", line, re.I):
            found.setdefault(kind, m.end())
    if "amount" in found and ("debit" in found or "credit" in found):
        del found["amount"]  # 'Withdrawal Amount' / 'Deposit Amount' headings
    if not (found.keys() & {"debit", "amount"}) or not re.search(r"date", line, re.I):
        return None
    return found


def _nearest(cols, end):
    return min(cols, key=lambda k: abs(cols[k] - end))


def _year_fill(token, year):
    """'01/31', '31 Jan' or 'Jan 31' -> the same with a year; (token, True) if a year was added."""
    t = re.sub(r"(?i)\b(sep)t\b", r"\1", token.replace(".", " ").strip()) if re.search("[a-z]", token, re.I) else token
    t = " ".join(t.split())
    if re.fullmatch(r"\d{1,2}[-/.]\d{1,2}", t):
        return re.sub(r"[-.]", "/", t) + f"/{year}", True
    if re.fullmatch(r"\d{1,2}[ -]" + _MON, t, re.I) or re.fullmatch(_MON + r" \d{1,2}", t, re.I):
        return t.replace("-", " ") + f" {year}", True
    return t, False


def parse_text(text, dayfirst=None, info=None):
    """Charges (money out, positive) from the layout text of a statement."""
    years = [int(y) for y in re.findall(r"(?<!\d)(20\d{2})(?!\d)", text)]
    year = max(years) if years else date.today().year
    rows, cols, prev = [], None, None
    for line in text.splitlines():
        head = _columns(line)
        if head:
            cols, prev = head, None
            continue
        m = _LEAD.match(line)
        amounts = list(_AMT.finditer(line, m.end() if m else 0))
        if m and amounts:
            desc = " ".join(line[m.end():amounts[0].start()].split())
            if desc:
                rows.append([m.group(1), [(a.group(0), a.end()) for a in amounts], desc])
                prev = m.end()
                continue
        elif prev is not None and line.strip() and not m and not amounts \
                and abs(len(line) - len(line.lstrip()) - prev) <= 2:
            rows[-1][2] += " " + " ".join(line.split())  # a long narration wrapped onto the next line
        prev = None
    if dayfirst is None:
        dayfirst = _looks_dayfirst(r[0] for r in rows)
    currency = guess_currency([text[:20000]])
    if dayfirst is None:
        dayfirst = currency not in ("", "USD")
    if info is not None:
        info.update(currency=currency, dayfirst=dayfirst)
    out = []
    for token, amounts, desc in rows:
        filled, guessed = _year_fill(token, year)
        try:
            d = parse_date(filled, dayfirst)
        except ValueError:
            continue
        charge = _charge(amounts, cols)
        if charge and charge > 0:
            out.append((d, guessed, desc, round(charge, 2)))
    # Dates printed without a year: a December charge on a statement that runs into January is last year's.
    months = {d.month for d, guessed, _, _ in out if guessed}
    wraps = months & {11, 12} and months & {1, 2}
    return [Txn(d.replace(year=d.year - 1) if guessed and wraps and d.month >= 11 else d, desc, amt)
            for d, guessed, desc, amt in out]


def _value(token):
    t = token.strip()
    credit = bool(re.search(r"cr\.?$", t, re.I)) or (t.endswith("-") and not t.endswith("--"))
    debit = bool(re.search(r"dr\.?$", t, re.I))
    v = parse_amount(t.rstrip("-"))
    if v is None:
        return None, False, False
    return v, credit, debit


def _charge(amounts, cols):
    """How much money went out on this row, or None if it's a credit or a balance line."""
    if cols:
        for token, end in amounts:
            kind = _nearest(cols, end)
            v, credit, _ = _value(token)
            if v is None:
                continue
            if kind == "debit":
                return abs(v)
            if kind == "amount":
                return None if credit or v < 0 else v
        return None
    # No header: the first amount is the transaction, a second one is the running balance.
    v, credit, debit = _value(amounts[0][0])
    if v is None or credit:
        return None
    return abs(v) if debit else v


def load_pdf(path, dayfirst=None, info=None):
    exe = shutil.which("pdftotext")
    if not exe:
        raise ValueError("reading PDFs needs pdftotext from poppler (apt install poppler-utils, "
                         "brew install poppler, or choco install poppler). Or export CSV/OFX instead.")
    done = subprocess.run([exe, "-layout", "-enc", "UTF-8", str(path), "-"], capture_output=True)
    if done.returncode != 0:
        msg = done.stderr.decode("utf-8", "replace").strip().splitlines()
        raise ValueError(f"pdftotext couldn't read it ({msg[-1] if msg else 'unknown error'}). "
                         "If the PDF is password protected, save an unlocked copy first.")
    text = done.stdout.decode("utf-8", "replace")
    if not text.strip():
        raise ValueError("no text in this PDF (it may be a scanned image). Export CSV/OFX from your bank instead.")
    return parse_text(text, dayfirst=dayfirst, info=info)
