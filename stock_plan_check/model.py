import json
from datetime import date
from decimal import Decimal, InvalidOperation
from typing import Any, Dict, List, NamedTuple, Optional

MAX_BYTES = 1000000
YEARS = (2025, 2026, 2027)
STATUSES = ("single", "mfj", "mfs")
KINDS = ("arms_length", "wash_sale", "gift", "related_party")
DIGITS = "0123456789"


class InputError(Exception):
    pass


class Vest(NamedTuple):
    when: date
    shares: int


class Grant(NamedTuple):
    id: str
    when: date
    shares: int
    strike: Decimal
    fmv: Decimal
    vests: List[Vest]
    accel: Optional[date]
    cancelled: Optional[date]


class Exercise(NamedTuple):
    lot: str
    grant_id: str
    when: date
    shares: int
    fmv: Decimal
    vest_date: date
    vest_fmv: Decimal


class Purchase(NamedTuple):
    lot: str
    offering: date
    when: date
    fmv_grant: Decimal
    fmv_exercise: Decimal
    paid: Decimal
    as_if: Decimal
    shares: int


class Sale(NamedTuple):
    lot: str
    when: date
    shares: int
    realized: Decimal
    kind: str


class Ledger(NamedTuple):
    year: int
    status: str
    grants: List[Grant]
    exercises: List[Exercise]
    purchases: List[Purchase]
    sales: List[Sale]
    stated: Dict[str, Any]
    amti_other: Decimal


def _no_float(text: str) -> Any:
    raise InputError("a float literal is not allowed; use a decimal string")


def _no_const(text: str) -> Any:
    raise InputError("invalid JSON constant " + text)


def parse_bytes(data: bytes) -> Any:
    if len(data) > MAX_BYTES:
        raise InputError("file is larger than 1000000 bytes")
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        raise InputError("not valid UTF-8")
    try:
        return json.loads(text, parse_float=_no_float, parse_constant=_no_const)
    except ValueError:
        raise InputError("invalid JSON")
    except RecursionError:
        raise InputError("invalid JSON")


def keys(obj: Any, names: List[str], where: str, optional: Optional[List[str]] = None) -> Dict[str, Any]:
    if not isinstance(obj, dict):
        raise InputError(where + " must be an object")
    allowed = set(names) | set(optional or [])
    for k in obj:
        if k not in allowed:
            raise InputError(where + ": unknown key " + str(k))
    for k in names:
        if k not in obj:
            raise InputError(where + ": missing key " + k)
    return obj


def text_of(v: Any, where: str) -> str:
    if not isinstance(v, str) or not v or len(v) > 40 or any(ord(c) < 33 or ord(c) > 126 for c in v):
        raise InputError(where + " must be a short printable ASCII string")
    return v


def whole(v: Any, where: str) -> int:
    if isinstance(v, bool) or not isinstance(v, int) or v < 1 or v > 100000000:
        raise InputError(where + " must be a whole number from 1 to 100000000")
    return v


def money(v: Any, where: str, negative: bool = False) -> Decimal:
    if not isinstance(v, str) or not v or len(v) > 20:
        raise InputError(where + " must be a decimal string")
    body = v[1:] if negative and v[0] == "-" else v
    parts = body.split(".")
    if len(parts) > 2 or not all(p and all(c in DIGITS for c in p) for p in parts):
        raise InputError(where + " must be a decimal string")
    try:
        return Decimal(v)
    except InvalidOperation:
        raise InputError(where + " must be a decimal string")


def day(v: Any, where: str) -> date:
    if not isinstance(v, str) or len(v) != 10 or v[4] != "-" or v[7] != "-":
        raise InputError(where + " must be a date YYYY-MM-DD")
    try:
        d = date(int(v[0:4]), int(v[5:7]), int(v[8:10]))
    except ValueError:
        raise InputError(where + " must be a real date YYYY-MM-DD")
    if d.year < 1990 or d.year > 2040:
        raise InputError(where + " must be between 1990 and 2040")
    return d


def listing(v: Any, where: str) -> List[Any]:
    if not isinstance(v, list) or len(v) > 500:
        raise InputError(where + " must be a list of at most 500 items")
    return v


def load_grant(raw: Any, n: int) -> Grant:
    w = "iso_grants[%d]" % n
    g = keys(raw, ["id", "grant_date", "shares", "strike", "grant_fmv", "vesting", "acceleration_events"], w, ["cancelled_date"])
    gid = text_of(g["id"], w + ".id")
    vests = []
    for i, r in enumerate(listing(g["vesting"], w + ".vesting")):
        v = keys(r, ["date", "shares"], w + ".vesting[%d]" % i)
        vests.append(Vest(day(v["date"], w + ".vesting.date"), whole(v["shares"], w + ".vesting.shares")))
    shares = whole(g["shares"], w + ".shares")
    if not vests or sum(v.shares for v in vests) != shares:
        raise InputError(w + ": vesting shares must add up to shares")
    when = day(g["grant_date"], w + ".grant_date")
    accel = None
    for i, r in enumerate(listing(g["acceleration_events"], w + ".acceleration_events")):
        e = keys(r, ["date", "ids"], w + ".acceleration_events[%d]" % i)
        ids = listing(e["ids"], w + ".acceleration_events.ids")
        if gid in [text_of(x, w + ".acceleration_events.ids") for x in ids]:
            d = day(e["date"], w + ".acceleration_events.date")
            accel = d if accel is None or d < accel else accel
    cancelled = day(g["cancelled_date"], w + ".cancelled_date") if g.get("cancelled_date") is not None else None
    if cancelled is not None and cancelled < when:
        raise InputError(w + ": cancelled_date is before grant_date")
    return Grant(gid, when, shares, money(g["strike"], w + ".strike"), money(g["grant_fmv"], w + ".grant_fmv"), vests, accel, cancelled)


def load_exercise(raw: Any, n: int) -> Exercise:
    w = "iso_exercises[%d]" % n
    e = keys(raw, ["lot", "grant_id", "date", "shares", "fmv_at_exercise", "vest_or_transferable_date", "fmv_at_vest_or_transferable"], w)
    return Exercise(text_of(e["lot"], w + ".lot"), text_of(e["grant_id"], w + ".grant_id"), day(e["date"], w + ".date"), whole(e["shares"], w + ".shares"),
                    money(e["fmv_at_exercise"], w + ".fmv_at_exercise"), day(e["vest_or_transferable_date"], w + ".vest_or_transferable_date"),
                    money(e["fmv_at_vest_or_transferable"], w + ".fmv_at_vest_or_transferable"))


def load_purchase(raw: Any, n: int) -> Purchase:
    w = "espp_purchases[%d]" % n
    p = keys(raw, ["lot", "offering_date", "purchase_date", "fmv_grant", "fmv_exercise", "price_paid", "price_as_if_grant", "shares"], w)
    paid = money(p["price_paid"], w + ".price_paid")
    as_if = paid if p["price_as_if_grant"] is None else money(p["price_as_if_grant"], w + ".price_as_if_grant")
    return Purchase(text_of(p["lot"], w + ".lot"), day(p["offering_date"], w + ".offering_date"), day(p["purchase_date"], w + ".purchase_date"),
                    money(p["fmv_grant"], w + ".fmv_grant"), money(p["fmv_exercise"], w + ".fmv_exercise"), paid, as_if, whole(p["shares"], w + ".shares"))


def load_sale(raw: Any, n: int) -> Sale:
    w = "sales[%d]" % n
    s = keys(raw, ["lot", "date", "shares", "amount_realized", "kind"], w)
    if s["kind"] not in KINDS:
        raise InputError(w + ".kind must be one of " + ", ".join(KINDS))
    return Sale(text_of(s["lot"], w + ".lot"), day(s["date"], w + ".date"), whole(s["shares"], w + ".shares"), money(s["amount_realized"], w + ".amount_realized"), s["kind"])


def load_stated(raw: Any) -> Dict[str, Any]:
    s = keys(raw, [], "stated", ["lots", "iso_portion", "amt_adjustment", "amt_exemption"])
    out: Dict[str, Any] = {}
    lots = s.get("lots", {})
    if not isinstance(lots, dict):
        raise InputError("stated.lots must be an object")
    for lot, r in lots.items():
        t = keys(r, [], "stated.lots." + lot, ["qualifying", "ordinary", "capital"])
        if "qualifying" in t and not isinstance(t["qualifying"], bool):
            raise InputError("stated.lots." + lot + ".qualifying must be true or false")
        out.setdefault("lots", {})[text_of(lot, "stated lot id")] = {
            "qualifying": t.get("qualifying"),
            "ordinary": money(t["ordinary"], "stated ordinary", True) if "ordinary" in t else None,
            "capital": money(t["capital"], "stated capital", True) if "capital" in t else None}
    port = s.get("iso_portion", {})
    if not isinstance(port, dict):
        raise InputError("stated.iso_portion must be an object")
    for gid, v in port.items():
        if isinstance(v, bool) or not isinstance(v, int) or v < 0:
            raise InputError("stated.iso_portion values must be whole numbers")
        out.setdefault("iso_portion", {})[text_of(gid, "stated grant id")] = v
    for k in ("amt_adjustment", "amt_exemption"):
        if k in s:
            out[k] = money(s[k], "stated " + k, True)
    return out


def load_ledger(data: bytes) -> Ledger:
    r = keys(parse_bytes(data), ["tax_year", "filing_status", "iso_grants", "iso_exercises", "espp_purchases", "sales", "stated", "amti_other"], "ledger")
    year = r["tax_year"]
    if isinstance(year, bool) or year not in YEARS:
        raise InputError("tax_year must be 2025, 2026 or 2027")
    if r["filing_status"] not in STATUSES:
        raise InputError("filing_status must be single, mfj or mfs")
    grants = [load_grant(x, i) for i, x in enumerate(listing(r["iso_grants"], "iso_grants"))]
    exercises = [load_exercise(x, i) for i, x in enumerate(listing(r["iso_exercises"], "iso_exercises"))]
    purchases = [load_purchase(x, i) for i, x in enumerate(listing(r["espp_purchases"], "espp_purchases"))]
    sales = [load_sale(x, i) for i, x in enumerate(listing(r["sales"], "sales"))]
    gids = [g.id for g in grants]
    lots = [e.lot for e in exercises] + [p.lot for p in purchases]
    if len(set(gids)) != len(gids) or len(set(lots)) != len(lots):
        raise InputError("grant ids and lot ids must be unique")
    by_grant = {g.id: g for g in grants}
    used: Dict[str, int] = {}
    for e in exercises:
        if e.grant_id not in by_grant:
            raise InputError("iso_exercises: unknown grant_id " + e.grant_id)
        used[e.grant_id] = used.get(e.grant_id, 0) + e.shares
        if used[e.grant_id] > by_grant[e.grant_id].shares:
            raise InputError("iso_exercises: more shares than grant " + e.grant_id)
        if e.when < by_grant[e.grant_id].when:
            raise InputError("iso_exercises: exercise before grant " + e.grant_id)
    for p in purchases:
        if p.when < p.offering:
            raise InputError("espp_purchases: purchase_date before offering_date")
    size = {e.lot: e.shares for e in exercises}
    size.update({p.lot: p.shares for p in purchases})
    start = {e.lot: e.when for e in exercises}
    start.update({p.lot: p.when for p in purchases})
    sold: Dict[str, int] = {}
    for s in sales:
        if s.lot not in size:
            raise InputError("sales: unknown lot " + s.lot)
        sold[s.lot] = sold.get(s.lot, 0) + s.shares
        if sold[s.lot] > size[s.lot] or s.when < start[s.lot]:
            raise InputError("sales: lot " + s.lot + " is oversold or sold before it was bought")
    if len(sold) != len(sales):
        raise InputError("sales: at most one sale per lot")
    stated = load_stated(r["stated"])
    for lot in stated.get("lots", {}):
        if lot not in size:
            raise InputError("stated.lots: unknown lot " + lot)
    for gid in stated.get("iso_portion", {}):
        if gid not in by_grant:
            raise InputError("stated.iso_portion: unknown grant " + gid)
    return Ledger(year, r["filing_status"], grants, exercises, purchases, sales, stated, money(r["amti_other"], "amti_other"))
