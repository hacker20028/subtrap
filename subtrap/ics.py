"""Calendar reminders (.ics) a few days before each expected renewal."""
from calendar import monthrange
from datetime import date, timedelta

_MONTHS = {"monthly": 1, "quarterly": 3, "yearly": 12}


def _esc(text):
    return (str(text).replace("\\", "\\\\").replace(";", "\\;")
            .replace(",", "\\,").replace("\n", "\\n"))


def _month_end(d):
    return monthrange(d.year, d.month)[1]


def next_renewal(sub, today):
    """The first expected charge after `today`, on the same day of the month as before."""
    if sub.cadence == "weekly":
        return sub.last + timedelta(days=7 * max(1, (today - sub.last).days // 7 + 1))
    step = _MONTHS.get(sub.cadence)
    if not step:
        return None
    # something billed on the 31st lands on the 28th in February, then goes back to the 31st
    day = sub.last.day
    if day == _month_end(sub.last):
        day = max(day, sub.first.day)
    nxt, months = sub.last, sub.last.year * 12 + sub.last.month - 1
    while nxt <= max(today, sub.last):
        months += step
        nxt = date(months // 12, months % 12 + 1, 1)
        nxt = nxt.replace(day=min(day, _month_end(nxt)))
    return nxt


def upcoming(subs, today, within=30):
    """[(date, Subscription), ...] renewing in the next `within` days, soonest first. Stopped ones are skipped."""
    out = []
    for s in subs:
        if "looks stopped" in s.flags:
            continue
        nxt = next_renewal(s, today)
        if nxt is not None and (nxt - today).days <= within:
            out.append((nxt, s))
    out.sort(key=lambda pair: (pair[0], pair[1].name))
    return out


def render_ics(subs, today, days_before=3):
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//subtrap//renewal reminders//EN"]
    for s in subs:
        if "looks stopped" in s.flags:
            continue
        nxt = next_renewal(s, today)
        if nxt is None:
            continue
        remind = nxt - timedelta(days=days_before)
        desc = f"{s.name} renews around {nxt} for about {s.amount:.2f} ({s.yearly_cost:.2f} a year)."
        if s.cancel_url:
            desc += f" Cancel: {s.cancel_url}"
        uid = f"subtrap-{''.join(c for c in s.name.lower() if c.isalnum())}-{nxt:%Y%m%d}@subtrap"
        lines += [
            "BEGIN:VEVENT", f"UID:{uid}", f"DTSTAMP:{today:%Y%m%d}T000000Z",
            f"DTSTART;VALUE=DATE:{remind:%Y%m%d}",
            f"DTEND;VALUE=DATE:{remind + timedelta(days=1):%Y%m%d}",
            f"SUMMARY:{_esc('Keep or cancel ' + s.name + '?')}",
            f"DESCRIPTION:{_esc(desc)}", "END:VEVENT",
        ]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"
