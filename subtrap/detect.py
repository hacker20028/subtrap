"""Find recurring charges: same merchant, regular gaps, similar amounts."""
from collections import defaultdict
from dataclasses import dataclass, field
from statistics import median

from .merchants import BILLERS, cancel_url, kind, normalize

CADENCES = [  # name, typical days, tolerance, charges per year
    ("weekly", 7, 2, 52),
    ("monthly", 30.4, 4, 12),
    ("quarterly", 91, 8, 4),
    ("yearly", 365, 20, 1),
]


@dataclass
class Subscription:
    name: str
    cadence: str
    amount: float
    yearly_cost: float
    charges: int
    first: object
    last: object
    cancel_url: str = None
    flags: list = field(default_factory=list)


def _cadence(gaps):
    m = median(gaps)
    for name, days, tol, per_year in CADENCES:
        if abs(m - days) <= tol:
            ok = sum(1 for g in gaps if abs(g - days) <= tol * 2)
            if ok >= max(1, round(len(gaps) * 0.6)):
                return name, per_year
    return None, None


def detect(txns, min_charges=2, today=None):
    """Return Subscription objects, most expensive per year first."""
    groups = defaultdict(list)
    for t in txns:
        groups[normalize(t.description)].append(t)
    subs = []
    for name, ts in groups.items():
        ts.sort(key=lambda t: t.day)
        # one charge per billing date is enough to measure gaps. The same amount again
        # on the same day or a couple of days later is usually a double charge you can
        # get back, so remember it (not for Apple/Amazon, who bill many things at one price).
        dedup, twice = [], []
        for t in ts:
            if dedup:
                prev = dedup[-1]
                same_amount = abs(t.amount - prev.amount) <= max(0.01, prev.amount * 0.01)
                if prev.day == t.day or (same_amount and (t.day - prev.day).days <= 3):
                    if same_amount and name not in BILLERS:
                        twice.append(t.day)
                    continue
            dedup.append(t)
        known = cancel_url(name) is not None
        if len(dedup) < min_charges and not (known and len(dedup) == 1 and False):
            continue
        gaps = [(b.day - a.day).days for a, b in zip(dedup, dedup[1:])]
        cadence, per_year = _cadence(gaps)
        if not cadence:
            continue
        amounts = [t.amount for t in dedup]
        latest = amounts[-1]
        typical = median(amounts)
        # amounts of a real subscription barely move; groceries swing wildly
        if max(amounts) > 2.5 * max(min(amounts), 0.01) and not known and min(amounts) > 1.5:
            continue
        flags = []
        early = [a for a in amounts[:-1] if a < typical * 0.3]
        if early and amounts[-1] >= typical * 0.9:
            flags.append("trial turned paid")
        paid = [a for a in amounts if a >= typical * 0.3]
        if len(paid) >= 3 and latest > paid[0] * 1.01:
            flags.append(f"price went up {paid[0]:.2f} -> {latest:.2f}")
        flags += [f"charged twice on {d}" for d in twice]
        if today is not None:
            days_by = {"weekly": 7, "monthly": 30.4, "quarterly": 91, "yearly": 365}[cadence]
            if (today - dedup[-1].day).days > days_by * 1.8:
                flags.append("looks stopped")
        subs.append(Subscription(
            name=name, cadence=cadence, amount=latest,
            yearly_cost=round(latest * per_year, 2), charges=len(dedup),
            first=dedup[0].day, last=dedup[-1].day,
            cancel_url=cancel_url(name), flags=flags,
        ))
    subs.sort(key=lambda s: ("looks stopped" in s.flags, -s.yearly_cost))
    return subs


def overlaps(subs):
    """Active subscriptions that do the same job: [(kind, [Subscription, ...]), ...].

    Three music apps or two cloud drives is usually one too many. Stopped ones don't count.
    """
    by_kind = defaultdict(list)
    for s in subs:
        k = kind(s.name)
        if k and "looks stopped" not in s.flags:
            by_kind[k].append(s)
    found = [(k, sorted(v, key=lambda s: -s.yearly_cost)) for k, v in by_kind.items() if len(v) > 1]
    found.sort(key=lambda kv: -sum(s.yearly_cost for s in kv[1]))
    return found
