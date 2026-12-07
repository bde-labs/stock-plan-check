from datetime import date
from decimal import Decimal
from typing import Dict, NamedTuple

from .dates import first_qualifying_day
from .model import Exercise, Grant, Ledger, Purchase, Sale

ZERO = Decimal(0)


class Result(NamedTuple):
    lot: str
    sale: Sale
    granted: date
    first_day: date
    qualifying: bool
    ordinary: Decimal
    capital: Decimal


def iso_result(sale: Sale, ex: Exercise, g: Grant) -> Result:
    first = first_qualifying_day(g.when, ex.when)
    qualifying = sale.kind != "gift" and sale.when >= first
    basis = g.strike * sale.shares
    ordinary = ZERO
    if not qualifying:
        fmv = ex.vest_fmv if ex.vest_date > ex.when else ex.fmv
        ordinary = max(ZERO, (fmv - g.strike) * sale.shares)
        if sale.kind == "arms_length":
            ordinary = min(ordinary, max(ZERO, sale.realized - basis))
    return Result(sale.lot, sale, g.when, first, qualifying, ordinary, sale.realized - basis - ordinary)


def espp_result(sale: Sale, p: Purchase) -> Result:
    first = first_qualifying_day(p.offering, p.when)
    qualifying = sale.kind != "gift" and sale.when >= first
    paid = p.paid * sale.shares
    if qualifying:
        ordinary = min(max(ZERO, p.fmv_grant - p.as_if) * sale.shares, max(ZERO, sale.realized - paid))
    else:
        ordinary = max(ZERO, p.fmv_exercise - p.paid) * sale.shares
    return Result(sale.lot, sale, p.offering, first, qualifying, ordinary, sale.realized - paid - ordinary)


def results(led: Ledger) -> Dict[str, Result]:
    grants = {g.id: g for g in led.grants}
    exercises = {e.lot: e for e in led.exercises}
    purchases = {p.lot: p for p in led.purchases}
    out: Dict[str, Result] = {}
    for s in led.sales:
        if s.lot in exercises:
            out[s.lot] = iso_result(s, exercises[s.lot], grants[exercises[s.lot].grant_id])
        else:
            out[s.lot] = espp_result(s, purchases[s.lot])
    return out
