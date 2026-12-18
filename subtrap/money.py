"""Currencies: spot them in a statement and print amounts the way people there read them."""
import re

# code -> (symbol, words that give it away in a statement)
CURRENCIES = {
    "INR": ("₹", ["₹", "rs.", "rs ", "inr"]),
    "USD": ("$", ["usd", "us$"]),
    "EUR": ("€", ["€", "eur"]),
    "GBP": ("£", ["£", "gbp"]),
    "JPY": ("¥", ["jpy", "円"]),
    "CNY": ("¥", ["cny", "rmb", "元"]),
    "AUD": ("A$", ["aud", "a$"]),
    "CAD": ("C$", ["cad", "c$"]),
    "SGD": ("S$", ["sgd", "s$"]),
    "AED": ("AED ", ["aed", "د.إ"]),
    "PKR": ("Rs ", ["pkr"]),
    "BDT": ("৳", ["৳", "bdt"]),
    "NPR": ("Rs ", ["npr"]),
    "LKR": ("Rs ", ["lkr"]),
    "BRL": ("R$", ["r$", "brl"]),
    "ZAR": ("R ", ["zar"]),
    "NGN": ("₦", ["₦", "ngn"]),
    "KRW": ("₩", ["₩", "krw"]),
    "PHP": ("₱", ["₱", "php"]),
    "IDR": ("Rp ", ["idr", "rp "]),
    "MXN": ("MX$", ["mxn"]),
    "CHF": ("CHF ", ["chf"]),
    "SEK": ("kr ", ["sek"]),
    "NOK": ("kr ", ["nok"]),
    "DKK": ("kr ", ["dkk"]),
    "PLN": ("zł ", ["zł", "pln"]),
    "TRY": ("₺", ["₺", "try"]),
}
NO_DECIMALS = {"JPY", "KRW", "IDR"}


def guess_currency(texts):
    """Most likely currency code from header names and amount cells, or '' if nothing says."""
    votes = {}
    for t in texts:
        low = f" {str(t).lower()} "
        for code, (_, words) in CURRENCIES.items():
            for w in words:
                if re.search(r"(?<![a-z])" + re.escape(w.strip()) + r"(?![a-z])", low):
                    votes[code] = votes.get(code, 0) + 1
                    break
        if re.search(r"(?<![\d,])\d{1,2},\d{2},\d{3}(?![\d])", low):  # 1,24,351 lakh grouping
            votes["INR"] = votes.get("INR", 0) + 1
        if "$" in low and not re.search(r"[a-z]\$", low):
            votes["USD"] = votes.get("USD", 0) + 1
    return max(votes, key=votes.get) if votes else ""


def _indian_group(n):
    """1234567 -> '12,34,567' (lakh/crore grouping)."""
    s = str(n)
    if len(s) <= 3:
        return s
    head, tail = s[:-3], s[-3:]
    parts = []
    while len(head) > 2:
        parts.insert(0, head[-2:])
        head = head[:-2]
    if head:
        parts.insert(0, head)
    return ",".join(parts + [tail])


def fmt(amount, currency=""):
    """Format an amount for display: fmt(123456.5, 'INR') -> '₹1,23,456.50'."""
    code = (currency or "").upper()
    neg = amount < 0
    amount = abs(amount)
    if code in NO_DECIMALS:
        body = f"{round(amount):,}"
    elif code == "INR":
        whole, frac = f"{amount:.2f}".split(".")
        body = f"{_indian_group(int(whole))}.{frac}"
    else:
        body = f"{amount:,.2f}"
    if code in CURRENCIES:
        body = CURRENCIES[code][0] + body
    elif code:
        body = f"{code} {body}"
    return ("-" if neg else "") + body
