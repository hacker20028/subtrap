"""Read bank and card statement exports."""
import csv
import math
import re
from dataclasses import dataclass
from datetime import date, datetime
from html import unescape
from pathlib import Path
from xml.etree import ElementTree

from .money import guess_currency

# Header names, compared after lowercasing and dropping punctuation and "(INR)"-style notes.
# Earlier names win, so a real transaction date beats a value date.
DATE_COLS = ["date", "transaction date", "txn date", "tran date", "trans date", "posted date", "posting date",
             "booking date", "value date", "value dt"]
DESC_COLS = ["description", "narration", "particulars", "transaction remarks", "remarks", "transaction details",
             "merchant", "payee", "name", "details", "narrative", "memo"]
AMT_COLS = ["amount", "transaction amount", "txn amount", "value"]
DEBIT_COLS = ["debit", "debit amount", "withdrawal", "withdrawals", "withdrawal amt", "withdrawal amount",
              "money out", "dr", "dr amount", "paid out"]
CREDIT_COLS = ["credit", "credit amount", "deposit", "deposits", "deposit amt", "deposit amount",
               "money in", "cr", "cr amount", "paid in"]
DRCR_COLS = ["dr cr", "cr dr", "drcr", "type", "transaction type", "debit credit"]
_MONTHFIRST = ["%m/%d/%Y", "%m/%d/%y", "%m-%d-%Y"]
_DAYFIRST = ["%d/%m/%Y", "%d/%m/%y", "%d-%m-%Y", "%d-%m-%y", "%d.%m.%Y", "%d.%m.%y"]
_UNAMBIGUOUS = ["%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d", "%d %b %Y", "%d %b %y", "%d-%b-%Y", "%d-%b-%y",
                "%d/%b/%Y", "%d %B %Y", "%b %d, %Y", "%B %d, %Y", "%b %d %Y"]
DATE_FORMATS = _UNAMBIGUOUS + _MONTHFIRST + _DAYFIRST


@dataclass(frozen=True)
class Txn:
    day: date
    description: str
    amount: float  # positive = money out (a charge)


def _key(h):
    h = re.sub(r"\(.*?\)", " ", (h or "").lower())
    return " ".join(re.sub(r"[^a-z]+", " ", h).split())


def _find(header, names):
    low = {}
    for h in header:
        low.setdefault(_key(h), h)
    for n in names:
        if n in low:
            return low[n]
    return None


def parse_date(s, dayfirst=False):
    s = " ".join(s.strip().split()[:1]) if re.match(r"^\S+\s+\d{1,2}:\d{2}", s.strip()) else s.strip()
    fmts = _UNAMBIGUOUS + (_DAYFIRST + _MONTHFIRST if dayfirst else _MONTHFIRST + _DAYFIRST)
    for f in fmts:
        try:
            return datetime.strptime(s, f).date()
        except ValueError:
            pass
    raise ValueError(f"unrecognised date: {s!r}")


def parse_amount(s):
    """'Rs.1,23,456.78' -> 123456.78, '1.234,56 €' -> 1234.56, '499.00 Dr' -> -499.0, '(9.99)' -> -9.99."""
    s = (s or "").strip()
    if not s:
        return None
    low = s.lower()
    neg = (s.startswith("(") and s.endswith(")")) or bool(re.search(r"\bdr\.?$", low))
    if re.search(r"\bcr\.?$", low):
        neg = False
    num = re.sub(r"[^\d.,\-]", "", re.sub(r"[a-z]+\.", " ", low))  # 'rs.' must not leave a stray dot
    if num.startswith("-"):
        neg, num = True, num[1:]
    num = num.replace("-", "")
    if "," in num and "." in num:
        dec = "," if num.rfind(",") > num.rfind(".") else "."
        num = num.replace("." if dec == "," else ",", "").replace(",", ".")
    elif "," in num:
        if re.fullmatch(r"\d{1,3}(,\d{2,3})+", num) and not re.fullmatch(r"\d+,\d{2}", num):
            num = num.replace(",", "")
        else:
            num = num.replace(",", ".")
    elif num.count(".") > 1:
        num = num.replace(".", "")
    num = num.strip(".")
    if not re.fullmatch(r"\d+(\.\d+)?", num):
        return None
    v = float(num)
    return -v if neg else v


def _looks_dayfirst(cells):
    """True if any numeric date has a first part above 12 (31/01/2026), False if a second part does."""
    for c in cells:
        m = re.match(r"\s*(\d{1,2})[/.\-](\d{1,2})[/.\-]\d{2,4}", c or "")
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if a > 12 >= b:
                return True
            if b > 12 >= a:
                return False
    return None


def _read_rows(path):
    raw = Path(path).read_bytes()
    for enc in ("utf-8-sig", "cp1252"):
        try:
            text = raw.decode(enc)
            break
        except UnicodeDecodeError:
            continue
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=",;\t|")
    except csv.Error:
        dialect = csv.excel
    return list(csv.reader(text.splitlines(), dialect))


def load_csv(path, charges_negative=None, dayfirst=None, info=None):
    """Return a list of Txn charges (money out, positive amounts).

    Works with US, UK, EU and Indian bank exports: skips the account details banks put above
    the table, understands Debit/Credit or Withdrawal/Deposit columns, Dr/Cr markers,
    'Rs.' and '1.234,56' style amounts, and 31/01/2026 style dates.

    charges_negative: True if a single amount column writes charges as negative numbers.
    None = guess. dayfirst: None = guess from the dates. info: optional dict that gets
    'currency' (e.g. 'INR') and 'dayfirst'.
    """
    rows = _read_rows(path)
    hi = None
    for i, r in enumerate(rows[:60]):
        if _find(r, DATE_COLS) and _find(r, DESC_COLS) and (_find(r, AMT_COLS) or _find(r, DEBIT_COLS)):
            hi = i
            break
    if hi is None:
        if not rows:
            return []
        raise ValueError(f"couldn't find date/description/amount columns in {[c for c in rows[0] if c]}")
    header = [h.strip() for h in rows[hi]]
    data = [dict(zip(header, r)) for r in rows[hi + 1:] if any(c.strip() for c in r)]
    dc, sc = _find(header, DATE_COLS), _find(header, DESC_COLS)
    ac, dbc, crc = _find(header, AMT_COLS), _find(header, DEBIT_COLS), _find(header, CREDIT_COLS)
    tc = _find(header, DRCR_COLS)
    if dbc and not ac:
        ac = None
    elif dbc and ac:
        dbc = crc = None  # a single signed amount column is the clearer source
    if dayfirst is None:
        dayfirst = _looks_dayfirst(r.get(dc, "") for r in data)
    amount_cells = [v for r in data[:200] for k, v in r.items() if k not in (sc, dc)]
    currency = guess_currency(header + amount_cells)
    if dayfirst is None:
        dayfirst = currency not in ("", "USD")
    if info is not None:
        info.update(currency=currency, dayfirst=dayfirst)
    raw, marked = [], False
    for r in data:
        try:
            d = parse_date(r.get(dc) or "", dayfirst)
        except ValueError:
            continue
        if ac:
            cell = r.get(ac) or ""
            v = parse_amount(cell)
            if v is None:
                continue
            kind = (r.get(tc) or "").strip().lower() if tc else ""
            if kind[:1] in ("d", "w") or re.search(r"\bdr\.?$", cell.strip().lower()):
                v, marked = -abs(v), True
            elif kind[:1] in ("c",) or re.search(r"\bcr\.?$", cell.strip().lower()):
                v, marked = abs(v), True
        else:
            deb = parse_amount(r.get(dbc))
            cre = parse_amount(r.get(crc)) if crc else None
            v = -abs(deb) if deb else (abs(cre) if cre else None)
            marked = True
        if v is None:
            continue
        raw.append((d, (r.get(sc) or "").strip(), v))
    if marked:
        charges_negative = True
    elif charges_negative is None:
        charges_negative = sum(1 for _, _, v in raw if v < 0) >= len(raw) / 2
    out = []
    for d, desc, v in raw:
        charge = -v if charges_negative else v
        if charge > 0:
            out.append(Txn(d, desc, round(charge, 2)))
    return out


def _ofx_xml_records(data):
    def tag(node):
        return node.tag.rsplit("}", 1)[-1].upper()

    try:
        root = ElementTree.fromstring(data)
    except ElementTree.ParseError as e:
        raise ValueError("invalid OFX XML statement") from e
    if tag(root) != "OFX":
        raise ValueError("missing OFX statement")
    for node in root.iter():
        if tag(node) == "STMTTRN":
            yield {tag(child): (child.text or "").strip() for child in node}


def _ofx_sgml_records(data):
    # OFX 1.x header precedes the SGML payload; leaf tags may omit end tags.
    start = re.search(rb"<OFX\s*>", data, re.I)
    if not start:
        raise ValueError("missing OFX statement")
    header = {key.upper(): value for key, value in
              re.findall(rb"^(\w+):[ \t]*([^\r\n]+)", data[:start.start()], re.M)}
    charset = header.get(b"CHARSET", b"").strip().upper()
    encoding = header.get(b"ENCODING", b"").strip().upper()
    if charset in (b"1252", b"WINDOWS-1252", b"CP1252"):
        codec = "cp1252"
    elif charset in (b"8859-1", b"ISO-8859-1"):
        codec = "iso-8859-1"
    elif encoding == b"USASCII" and charset in (b"", b"NONE"):
        codec = "ascii"
    else:
        codec = "utf-8"
    try:
        text = data[start.start():].decode(codec)
    except UnicodeError as e:
        raise ValueError("cannot decode OFX statement text") from e
    if not re.search(r"</OFX\s*>\s*$", text, re.I):
        raise ValueError("OFX statement has no closing OFX tag")
    for row in re.findall(r"<STMTTRN\s*>(.*?)</STMTTRN\s*>", text, re.I | re.S):
        fields = re.findall(r"<(DTPOSTED|TRNAMT|NAME|MEMO)\s*>([^<]*)", row, re.I)
        yield {key.upper(): unescape(value.strip()) for key, value in fields}


def load_ofx(path):
    """Return money-out Txns from a local OFX/QFX bank or card statement."""
    data = Path(path).read_bytes()
    if data.startswith(b"\xef\xbb\xbf"):
        data = data[3:]
    if data.lstrip()[:10].upper() == b"OFXHEADER:":
        records = _ofx_sgml_records(data)
    else:
        records = _ofx_xml_records(data)

    out = []
    for row in records:
        posted = row.get("DTPOSTED", "")[:8]
        desc = row.get("NAME") or row.get("MEMO")
        if not desc or not re.fullmatch(r"[0-9]{8}", posted):
            continue
        try:
            day = datetime.strptime(posted, "%Y%m%d").date()
            amount = float(row.get("TRNAMT", ""))
        except ValueError:
            continue
        if math.isfinite(amount) and amount < 0:
            out.append(Txn(day, desc, round(-amount, 2)))
    return out
