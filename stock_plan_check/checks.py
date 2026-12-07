from decimal import Decimal
from typing import List, NamedTuple

from . import amt
from .income import results
from .iso100k import split
from .model import Ledger

CENT = Decimal("0.01")


class Finding(NamedTuple):
    scope: str
    check: str
    severity: str
    message: str

    def line(self, name: str) -> str:
        return "%s %s %s %s: %s" % (name, self.scope, self.check, self.severity, self.message)


def fmt(d: Decimal) -> str:
    q = d.quantize(CENT)
    return "{:f}".format(q if q == d else d.normalize())


def holding(led: Ledger) -> List[Finding]:
    out = []
    for lot, r in results(led).items():
        days = (r.sale.when - r.granted).days
        if not r.qualifying and r.sale.kind != "gift" and days > 730:
            out.append(Finding(lot, "holding-dates", "info", "%d days since grant passes a day count over 730; first qualifying day is %s" % (days, r.first_day)))
        want = led.stated.get("lots", {}).get(lot, {}).get("qualifying")
        if want is not None and want != r.qualifying:
            out.append(Finding(lot, "holding-dates", "error", "qualifying: expected %s, stated %s (sale %s, first qualifying day %s)" % (
                str(r.qualifying).lower(), str(want).lower(), r.sale.when, r.first_day)))
    return out


def iso100k(led: Ledger) -> List[Finding]:
    out = []
    parts = split(led.grants)
    for gid, (iso, nso) in parts.items():
        if nso:
            out.append(Finding(gid, "iso-100k", "info", "%d shares ISO, %d shares NSO under the 100,000 rule" % (iso, nso)))
        want = led.stated.get("iso_portion", {}).get(gid)
        if want is not None and want != iso:
            out.append(Finding(gid, "iso-100k", "error", "iso_portion: expected %d ISO shares (%d NSO), stated %d" % (iso, nso, want)))
    return out


def income(led: Ledger) -> List[Finding]:
    out = []
    for lot, r in results(led).items():
        st = led.stated.get("lots", {}).get(lot, {})
        for name, got in (("ordinary", r.ordinary), ("capital", r.capital)):
            if st.get(name) is not None and st[name] != got:
                out.append(Finding(lot, "disposition-income", "error", "%s: expected %s, stated %s" % (name, fmt(got), fmt(st[name]))))
    return out


def amt_checks(led: Ledger) -> List[Finding]:
    out = []
    rows = amt.adjustments(led)
    total = sum((a for _, a, _ in rows), Decimal(0))
    for lot, a, basis in rows:
        out.append(Finding(lot, "amt-adjustment", "info", "adjustment %s; AMT basis per share %s" % (fmt(a), fmt(basis))))
    year = str(led.year)
    want = led.stated.get("amt_adjustment")
    if want is not None and want != total:
        out.append(Finding(year, "amt-adjustment", "error", "amt_adjustment: expected %s, stated %s" % (fmt(total), fmt(want))))
    ex = amt.exemption(led.year, led.status, led.amti_other + total)
    stated = led.stated.get("amt_exemption")
    if stated is not None and stated != ex:
        out.append(Finding(year, "amt-adjustment", "error", "amt_exemption: expected %s for %d (%s, AMTI %s), stated %s" % (
            fmt(ex), led.year, led.status, fmt(led.amti_other + total), fmt(stated))))
        for y in amt.TABLES:
            if y != led.year and stated == amt.exemption(y, led.status, led.amti_other + total):
                out.append(Finding(year, "amt-adjustment", "info", "stated exemption matches the %d table" % y))
    return out


def evaluate(led: Ledger) -> List[Finding]:
    return holding(led) + iso100k(led) + income(led) + amt_checks(led)
