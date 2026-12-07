import contextlib
import copy
import io
import json
import os
import unittest
from datetime import date
from decimal import Decimal
from typing import Any, Dict, List, Optional, Tuple

from stock_plan_check import amt
from stock_plan_check.checks import evaluate
from stock_plan_check.cli import main
from stock_plan_check.dates import first_qualifying_day
from stock_plan_check.income import results
from stock_plan_check.iso100k import split
from stock_plan_check.model import InputError, Ledger, load_ledger

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
D = Decimal


def path(name: str) -> str:
    return os.path.join(ROOT, "samples", name)


def sample(name: str) -> Dict[str, Any]:
    with open(path(name), "rb") as fh:
        data: Dict[str, Any] = json.loads(fh.read().decode("utf-8"))
    return data


def build(obj: Dict[str, Any]) -> Ledger:
    return load_ledger(json.dumps(obj).encode("utf-8"))


def grant(gid: str, when: str, shares: int, fmv: str, vest: str, accel: Optional[List[str]] = None, cancelled: Optional[str] = None,
          accel_date: str = "2026-05-01") -> Dict[str, Any]:
    g: Dict[str, Any] = {"id": gid, "grant_date": when, "shares": shares, "strike": fmv, "grant_fmv": fmv,
                         "vesting": [{"date": vest, "shares": shares}],
                         "acceleration_events": [{"date": accel_date, "ids": accel}] if accel else []}
    if cancelled:
        g["cancelled_date"] = cancelled
    return g


def empty(year: int = 2026, status: str = "single") -> Dict[str, Any]:
    return {"tax_year": year, "filing_status": status, "iso_grants": [], "iso_exercises": [], "espp_purchases": [], "sales": [], "stated": {}, "amti_other": "0.00"}


def one_iso(strike: str, exercise: str, fmv: str, sale_date: str, realized: str, kind: str = "arms_length", vest_date: Optional[str] = None,
            vest_fmv: Optional[str] = None, grant_date: str = "2025-01-01", year: int = 2026) -> Dict[str, Any]:
    o = empty(year)
    o["iso_grants"] = [grant("G", grant_date, 10, strike, "2025-01-01")]
    o["iso_exercises"] = [{"lot": "L", "grant_id": "G", "date": exercise, "shares": 1, "fmv_at_exercise": fmv,
                           "vest_or_transferable_date": vest_date or exercise, "fmv_at_vest_or_transferable": vest_fmv or fmv}]
    if sale_date:
        o["sales"] = [{"lot": "L", "date": sale_date, "shares": 1, "amount_realized": realized, "kind": kind}]
    return o


def one_espp(realized: str, sale_date: str) -> Dict[str, Any]:
    o = empty()
    o["espp_purchases"] = [{"lot": "P", "offering_date": "2024-01-01", "purchase_date": "2024-06-30", "fmv_grant": "100.00", "fmv_exercise": "120.00",
                            "price_paid": "85.00", "price_as_if_grant": "85.00", "shares": 1}]
    o["sales"] = [{"lot": "P", "date": sale_date, "shares": 1, "amount_realized": realized, "kind": "arms_length"}]
    return o


def got(o: Dict[str, Any]) -> Tuple[bool, Decimal, Decimal]:
    r = results(build(o))[o["sales"][0]["lot"]]
    return r.qualifying, r.ordinary, r.capital


def lines(o: Dict[str, Any]) -> List[str]:
    return [f.line("x") for f in evaluate(build(o))]


def run(args: List[str]) -> Tuple[int, str, str]:
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        code = main(args)
    return code, out.getvalue(), err.getvalue()


class StockPlanCheckTests(unittest.TestCase):
    def test_grant_june1_2006_first_good_day_june2_2008(self) -> None:
        self.assertEqual(first_qualifying_day(date(2006, 6, 1), date(2006, 12, 1)), date(2008, 6, 2))
        self.assertEqual(first_qualifying_day(date(2008, 2, 29), date(2008, 2, 29)), date(2010, 3, 2))
        self.assertEqual(got(one_iso("10.00", "2006-12-01", "30.00", "2008-06-02", "50.00", grant_date="2006-06-01"))[0], True)
        self.assertEqual(got(one_iso("10.00", "2006-12-01", "30.00", "2008-06-01", "50.00", grant_date="2006-06-01"))[0], False)

    def test_leap_year_day_count_trap(self) -> None:
        o = one_iso("10.00", "2006-12-01", "30.00", "2008-06-01", "50.00", grant_date="2006-06-01")
        self.assertEqual((date(2008, 6, 1) - date(2006, 6, 1)).days, 731)
        o["stated"] = {"lots": {"L": {"qualifying": True}}}
        out = lines(o)
        self.assertTrue(any("L holding-dates info: 731 days since grant" in x and "2008-06-02" in x for x in out))
        self.assertTrue(any("L holding-dates error: qualifying: expected false, stated true" in x for x in out))

    def test_reg_1_422_4_example3_acceleration(self) -> None:
        o = empty()
        ids = ["A", "B", "C"]
        o["iso_grants"] = [grant("A", "2025-01-01", 60000, "1.00", "2028-01-01", ids), grant("B", "2025-02-01", 50000, "1.00", "2028-01-01", ids),
                           grant("C", "2025-03-01", 40000, "1.00", "2028-01-01", ids), grant("D", "2025-04-01", 50000, "1.00", "2028-01-01")]
        self.assertEqual(split(build(o).grants), {"A": (60000, 0), "B": (40000, 10000), "C": (0, 40000), "D": (50000, 0)})
        o["stated"] = {"iso_portion": {"B": 50000}}
        self.assertTrue(any("B iso-100k error: iso_portion: expected 40000 ISO shares (10000 NSO), stated 50000" in x for x in lines(o)))

    def test_reg_1_422_4_cancel_before_first_year_disregarded(self) -> None:
        o = empty()
        o["iso_grants"] = [grant("X", "2025-01-01", 60000, "1.00", "2027-01-01", cancelled="2026-06-01"), grant("Y", "2025-02-01", 60000, "1.00", "2027-01-01")]
        self.assertEqual(split(build(o).grants), {"X": (0, 0), "Y": (60000, 0)})
        o["iso_grants"][0]["cancelled_date"] = "2027-06-01"
        self.assertEqual(split(build(o).grants), {"X": (60000, 0), "Y": (40000, 20000)})

    def test_iso_dd_cap_arms_length(self) -> None:
        self.assertEqual(got(one_iso("10.00", "2025-06-01", "30.00", "2025-12-01", "22.00")), (False, D(12), D(0)))

    def test_iso_dd_wash_sale_no_cap(self) -> None:
        self.assertEqual(got(one_iso("10.00", "2025-06-01", "30.00", "2025-12-01", "22.00", "wash_sale")), (False, D(20), D(-8)))

    def test_iso_dd_unvested_uses_vest_fmv(self) -> None:
        o = one_iso("20.00", "2026-03-01", "30.00", "2026-12-01", "200.00", vest_date="2026-09-01", vest_fmv="145.00")
        self.assertEqual(got(o), (False, D(125), D(55)))

    def test_espp_qd_lookback_lesser_of(self) -> None:
        self.assertEqual(got(one_espp("150.00", "2026-07-01")), (True, D(15), D(50)))
        self.assertEqual(got(one_espp("90.00", "2026-07-01")), (True, D(5), D(0)))

    def test_espp_dd_loss_still_ordinary(self) -> None:
        self.assertEqual(got(one_espp("90.00", "2025-01-01")), (False, D(35), D(-30)))

    def test_pub525_example7_transferable_date(self) -> None:
        o = one_iso("100.00", "2026-03-01", "600.00", "", "0", vest_date="2026-09-01", vest_fmv="800.00")
        rows = amt.adjustments(build(o))
        self.assertEqual([(lot, a) for lot, a, _ in rows], [("L", D(700))])
        self.assertNotEqual(rows[0][1], D(500))

    def test_same_year_sale_no_amt_adjustment(self) -> None:
        o = one_iso("10.00", "2026-03-01", "30.00", "2026-12-01", "40.00")
        self.assertEqual(amt.adjustments(build(o))[0][1], D(0))
        o["sales"] = []
        self.assertEqual(amt.adjustments(build(o))[0][1], D(20))
        o["sales"] = [{"lot": "L", "date": "2027-01-05", "shares": 1, "amount_realized": "40.00", "kind": "arms_length"}]
        self.assertEqual(amt.adjustments(build(o))[0][1], D(20))

    def test_amt_exemption_2025_2026_2027_single_600k(self) -> None:
        self.assertEqual([amt.exemption(y, "single", D(600000)) for y in (2025, 2026, 2027)], [D(88100), D(40100), D(50975)])
        self.assertEqual(amt.complete_phaseout(2026, "single"), D(680200))
        self.assertEqual(amt.complete_phaseout(2026, "mfj"), D(1280400))
        self.assertEqual([amt.complete_phaseout(2027, s) for s in ("single", "mfj", "mfs")], [D(701950), D(1321300), D(660650)])
        self.assertEqual(amt.exemption(2027, "mfj", D(1321300)), D(0))
        o = empty(2026)
        o["amti_other"] = "600000.00"
        o["stated"] = {"amt_exemption": "88100.00"}
        out = lines(o)
        self.assertTrue(any("2026 amt-adjustment error: amt_exemption: expected 40100.00 for 2026" in x for x in out))
        self.assertTrue(any("matches the 2025 table" in x for x in out))

    def test_float_input_exit_2(self) -> None:
        code, out, err = run([path("float.json")])
        self.assertEqual((code, out), (2, ""))
        self.assertTrue(err.startswith("error: ") and "float literal" in err)
        with self.assertRaises(InputError):
            load_ledger(json.dumps(sample("ledger.json")).replace('"strike": "10.00"', '"strike": 10.0', 1).encode("utf-8"))
        self.assertEqual(run(["--bogus"])[0], 2)

    def test_cli_clean_sample_exit_0(self) -> None:
        code, out, err = run([path("ledger.json")])
        self.assertEqual((code, err), (0, ""))
        self.assertTrue(out.endswith("files: 1, errors: 0, warnings: 0" + chr(10)))
        self.assertIn("G2 iso-100k info: 4166 shares ISO, 3834 shares NSO", out)

    def test_cli_bad_sample_exit_1(self) -> None:
        code, out, err = run([path("bad_ledger.json")])
        self.assertEqual((code, err), (1, ""))
        self.assertTrue(out.endswith("files: 1, errors: 9, warnings: 0" + chr(10)))
        self.assertIn("iso-4 disposition-income error: ordinary: expected 20000.00, stated 15000.00", out)
        self.assertIn("2026 amt-adjustment error: amt_exemption: expected 48000.00", out)
        self.assertTrue(all(32 <= ord(c) < 127 or c == chr(10) for c in out))
        spoiled = copy.deepcopy(sample("ledger.json"))
        spoiled["sales"][0]["lot"] = "nope"
        with self.assertRaises(InputError):
            build(spoiled)


if __name__ == "__main__":
    unittest.main()
