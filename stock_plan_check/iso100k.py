from datetime import date
from decimal import Decimal
from typing import Dict, List, Tuple

from .model import Grant

LIMIT = Decimal("100000")


def first_exercisable(g: Grant, vest: date) -> date:
    if g.accel is not None and g.accel >= g.when and g.accel < vest:
        return g.accel
    return vest


def split(grants: List[Grant]) -> Dict[str, Tuple[int, int]]:
    """ISO and NSO share counts per grant, filling each calendar year to 100,000 in grant order."""
    tranches = []
    for g in grants:
        for v in g.vests:
            eff = first_exercisable(g, v.when)
            if g.cancelled is not None and g.cancelled.year < eff.year:
                continue
            tranches.append((eff.year, g.when, g.id, eff, v.shares, g))
    tranches.sort(key=lambda t: (t[0], t[1], t[2], t[3]))
    used: Dict[int, Decimal] = {}
    out: Dict[str, Tuple[int, int]] = {g.id: (0, 0) for g in grants}
    for year, _, gid, _, shares, g in tranches:
        room = max(Decimal(0), LIMIT - used.get(year, Decimal(0)))
        if g.fmv * shares <= room:
            iso = shares
        else:
            iso = int(room // g.fmv)
        used[year] = used.get(year, Decimal(0)) + g.fmv * iso
        a, b = out[gid]
        out[gid] = (a + iso, b + shares - iso)
    return out
