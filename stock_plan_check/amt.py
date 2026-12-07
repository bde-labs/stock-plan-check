from decimal import Decimal
from typing import Dict, List, Tuple

from .model import Ledger

D = Decimal
ZERO = D(0)
HALF = D("0.50")
QUARTER = D("0.25")

# year -> (phaseout rate, {status: (exemption, phaseout threshold)})
TABLES: Dict[int, Tuple[Decimal, Dict[str, Tuple[Decimal, Decimal]]]] = {
    2025: (QUARTER, {"single": (D(88100), D(626350)), "mfj": (D(137000), D(1252700)), "mfs": (D(68500), D(626350))}),
    2026: (HALF, {"single": (D(90100), D(500000)), "mfj": (D(140200), D(1000000)), "mfs": (D(70100), D(500000))}),
    2027: (HALF, {"single": (D(93000), D(515950)), "mfj": (D(144700), D(1031900)), "mfs": (D(72350), D(515950))}),
}


def exemption(year: int, status: str, amti: Decimal) -> Decimal:
    rate, rows = TABLES[year]
    base, threshold = rows[status]
    return max(ZERO, base - rate * max(ZERO, amti - threshold))


def complete_phaseout(year: int, status: str) -> Decimal:
    rate, rows = TABLES[year]
    base, threshold = rows[status]
    return threshold + base / rate


def adjustments(led: Ledger) -> List[Tuple[str, Decimal, Decimal]]:
    """(lot, adjustment, AMT basis per share) for exercises whose vest or transferable date is in tax_year."""
    strikes = {g.id: g.strike for g in led.grants}
    sold = {s.lot: s for s in led.sales}
    out = []
    for e in led.exercises:
        if e.vest_date.year != led.year:
            continue
        s = sold.get(e.lot)
        same_year = s.shares if s is not None and s.when.year == e.vest_date.year else 0
        spread = e.vest_fmv - strikes[e.grant_id]
        out.append((e.lot, spread * (e.shares - same_year), e.vest_fmv))
    return out
