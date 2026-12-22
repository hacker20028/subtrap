import argparse
import json
import sys
from datetime import date
from pathlib import Path

from . import __version__
from .detect import detect, overlaps
from .merchants import kind
from .io import load_csv, load_ofx
from .pdf import load_pdf
from .report import render_html
from .ics import next_renewal, render_ics, upcoming
from .money import CURRENCIES, fmt


def main(argv=None):
    p = argparse.ArgumentParser(prog="subtrap", description="Find the subscriptions hiding in your bank statement. Nothing leaves your computer.")
    p.add_argument("statement", nargs="+", help="one or more CSV, OFX, QFX or PDF statements from your bank or card")
    p.add_argument("--json", action="store_true", help="machine-readable output")
    p.add_argument("--html", metavar="FILE", help="also write a report you can open in a browser")
    p.add_argument("--ics", metavar="FILE", help="calendar reminders 3 days before each renewal")
    p.add_argument("--dayfirst", action="store_true", default=None, help="CSV dates look like 31/01/2026 (usually guessed for you)")
    p.add_argument("--currency", metavar="CODE", help="show amounts in this currency, e.g. INR, EUR, GBP (usually guessed for you)")
    p.add_argument("--charges-positive", action="store_true", help="your CSV writes charges as positive numbers")
    p.add_argument("--soon", metavar="DAYS", type=int, default=30, help="list renewals due in the next DAYS days (default 30, 0 to hide)")
    p.add_argument("--ignore", metavar="NAME", action="append", default=[],
                   help="leave out charges you're happy with or that aren't subscriptions (rent, a loan EMI); repeatable, matches part of the name")
    p.add_argument("--version", action="version", version=f"subtrap {__version__}")
    a = p.parse_args(argv)
    txns, seen = [], []
    for path in a.statement:
        if Path(path).suffix.lower() in {".ofx", ".qfx"}:
            try:
                txns += load_ofx(path)
            except (OSError, ValueError) as e:
                p.error(f"{path}: {e}")
        elif Path(path).suffix.lower() == ".pdf":
            try:
                info = {}
                txns += load_pdf(path, dayfirst=a.dayfirst, info=info)
                if info.get("currency"):
                    seen.append(info["currency"])
            except (OSError, ValueError) as e:
                p.error(f"{path}: {e}")
        else:
            try:
                info = {}
                txns += load_csv(path, charges_negative=False if a.charges_positive else None,
                                 dayfirst=a.dayfirst, info=info)
                if info.get("currency"):
                    seen.append(info["currency"])
            except OSError as e:
                p.error(f"{path}: {e.strerror or e}")
            except (ValueError, UnicodeError) as e:
                hint = ""
                if "columns" in str(e):
                    hint = ("\n  Your bank uses column names subtrap doesn't know yet. Post the header row (no amounts!) at"
                            "\n  https://github.com/hacker20028/subtrap/issues/4 and we'll add it.")
                elif "date" in str(e) and not a.dayfirst:
                    hint = "\n  If your dates look like 31/01/2026, try --dayfirst."
                p.error(f"{path}: {e}{hint}")
    cur = (a.currency or (max(set(seen), key=seen.count) if seen else "")).upper()
    if a.currency and cur not in CURRENCIES and not cur.isalpha():
        p.error(f"--currency: {a.currency!r} isn't a currency code like INR or EUR")
    today = max((t.day for t in txns), default=date.today())
    subs = detect(txns, today=today)
    if a.ignore:
        drop = [w.strip().lower() for w in a.ignore if w.strip()]
        subs = [s for s in subs if not any(w in s.name.lower() for w in drop)]
    now = max(today, date.today())  # renewals are about the real calendar, even for an old statement
    if a.html:
        Path(a.html).write_text(render_html(subs, today, cur), encoding="utf-8")
        print(f"  report written to {a.html}", file=sys.stderr)
    if a.ics:
        Path(a.ics).write_text(render_ics(subs, today), encoding="utf-8", newline="")
        print(f"  reminders written to {a.ics}", file=sys.stderr)
    if a.json:
        json.dump([{**s.__dict__, "first": str(s.first), "last": str(s.last), "currency": cur or None, "kind": kind(s.name),
                   "next": None if "looks stopped" in s.flags else str(next_renewal(s, now) or "") or None} for s in subs], sys.stdout, indent=2)
        print()
        return
    active = [s for s in subs if "looks stopped" not in s.flags]
    if not subs:
        print("No recurring charges found. Either you're very disciplined or the statement needs more months (3+ works best).")
        return
    print(f"\n  subtrap found {len(active)} active subscription(s)\n")
    for s in subs:
        tag = "  " + ", ".join(s.flags) if s.flags else ""
        print(f"  {s.name:<22} {fmt(s.amount, cur):>11} {s.cadence:<9} = {fmt(s.yearly_cost, cur):>12}/yr{tag}")
        if s.cancel_url and "looks stopped" not in s.flags:
            print(f"  {'':<22} cancel: {s.cancel_url}")
    total = sum(s.yearly_cost for s in active)
    print(f"\n  Total: {fmt(total, cur)} a year ({fmt(total / 12, cur)} a month)\n")
    soon = upcoming(subs, now, a.soon) if a.soon > 0 else []
    if soon:
        print(f"  Coming up in the next {a.soon} days (estimated dates):")
        for when, s in soon:
            print(f"    {when:%a %d %b}  {s.name:<22} {fmt(s.amount, cur):>11}")
        print()
    dupes = overlaps(subs)
    for k, group in dupes:
        names = ", ".join(s.name for s in group)
        cost = sum(s.yearly_cost for s in group)
        print(f"  Doubled up on {k}: {names} ({fmt(cost, cur)}/yr together). {'Need both?' if len(group) == 2 else f'Need all {len(group)}?'}")
    if dupes:
        print()
