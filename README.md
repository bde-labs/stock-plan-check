# stock-plan-check

Catch wrong holding-period, $100K ISO limit, disposition income and AMT numbers in made-up employee stock-plan ledgers.

[![Checks](https://github.com/bde-labs/stock-plan-check/actions/workflows/checks.yml/badge.svg)](https://github.com/bde-labs/stock-plan-check/actions/workflows/checks.yml) ![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue) ![Zero Dependencies](https://img.shields.io/badge/dependencies-none-brightgreen) ![MIT License](https://img.shields.io/badge/license-MIT-green)

## Quickstart

Run directly with `uvx` or install with `pipx` (Python 3.9+, zero dependencies):

```sh
# Run without installing
uvx --from git+https://github.com/bde-labs/stock-plan-check stock-plan-check path/to/ledger.json

# Or install as a CLI command
pipx install git+https://github.com/bde-labs/stock-plan-check
stock-plan-check path/to/ledger.json

# Or clone the repository and run the module on the bundled synthetic samples
git clone https://github.com/bde-labs/stock-plan-check.git && cd stock-plan-check
python3 -B -m stock_plan_check samples/ledger.json
python3 -B -m stock_plan_check samples/bad_ledger.json
bash check
```

Output of `python3 -B -m stock_plan_check samples/bad_ledger.json` (exit code 1):

```text
samples/bad_ledger.json iso-1 holding-dates info: 868 days since grant passes a day count over 730; first qualifying day is 2027-02-11
samples/bad_ledger.json iso-1 holding-dates error: qualifying: expected false, stated true (sale 2026-06-01, first qualifying day 2027-02-11)
samples/bad_ledger.json iso-2 holding-dates error: qualifying: expected true, stated false (sale 2026-03-02, first qualifying day 2026-02-02)
samples/bad_ledger.json iso-4 holding-dates info: 1021 days since grant passes a day count over 730; first qualifying day is 2027-05-02
samples/bad_ledger.json G2 iso-100k info: 4166 shares ISO, 3834 shares NSO under the 100,000 rule
samples/bad_ledger.json G2 iso-100k error: iso_portion: expected 4166 ISO shares (3834 NSO), stated 4400
samples/bad_ledger.json iso-4 disposition-income error: ordinary: expected 20000.00, stated 15000.00
samples/bad_ledger.json iso-4 disposition-income error: capital: expected -5000.00, stated 0.00
...
samples/bad_ledger.json 2026 amt-adjustment info: stated exemption matches the 2025 table
files: 1, errors: 9, warnings: 0
```

An offline engineering checker and teaching aid for made-up employee stock-plan ledgers: incentive stock option (ISO) grants, exercises and sales, and employee stock purchase plan (ESPP) purchases and sales. It is not tax or investment advice and makes no exercise or sale recommendations. All data is synthetic. Standard library only, Python 3.9 or newer, no network.

## Run

```
python3 -B -m stock_plan_check LEDGER.json [LEDGER.json ...]
bash check
```

Output is one line per finding: `<ledger> <lot|grant|year> <check-id> <severity>: <message>`, then `files: N, errors: X, warnings: W`. Exit 1 if any `error`, 0 otherwise, 2 for bad input (one stderr line `error: <file>: <reason>`; money must be a decimal string, so a float literal exits 2).

## Ledger

`tax_year` (2025, 2026 or 2027), `filing_status` (`single`, `mfj`, `mfs`), `iso_grants`, `iso_exercises` (each with a `lot` id), `espp_purchases` (each with a `lot` id), `sales` (one per lot, `kind` is `arms_length`, `wash_sale`, `gift` or `related_party`), `stated` (what the ledger claims; every key is optional) and `amti_other`. See `samples/ledger.json`.

## Checks

1. `holding-dates`: a sale qualifies only on or after the later of (grant or offering date + 2 years + 1 day) and (exercise or purchase date + 1 year + 1 day). A Feb 29 anniversary rolls to Mar 1 before the extra day. A gift is always a disqualifying disposition. An `info` line flags a disqualifying sale that passes a plain day count over 730.
2. `iso-100k`: for each calendar year, grant-date value times shares first exercisable is filled to 100,000 in grant order; the rest is NSO, with partial splits. An acceleration counts from its trigger date. A cancellation in an earlier year than a tranche's first-exercisable year removes that tranche.
3. `disposition-income`: ISO disqualifying ordinary income is the fair market value at exercise (at vest if that date is later than the exercise date) minus the strike, capped at amount realized minus basis only for `arms_length` sales. ESPP qualifying ordinary income is the lesser of (grant FMV minus option price) and the gain; ESPP disqualifying ordinary income is exercise FMV minus price paid, uncapped, and raises basis.
4. `amt-adjustment`: for exercises whose vest or transferable date is in `tax_year`, adjustment is (FMV on that date minus strike) times the shares not sold in that same calendar year. The exemption comes from the Rev. Proc. 2024-40, 2025-32 and 2026-35 tables (25 percent phaseout in 2025, 50 percent from 2026) applied to `amti_other` plus the adjustment.

Out of scope: tentative minimum tax, the AMT credit, NSO and RSU withholding, section 83(i), QSBS, state AMT and wash-sale matching.


## Contributing

Bug reports, new made-up samples and rule fixes are welcome. Open an issue at https://github.com/bde-labs/stock-plan-check/issues or start a thread at https://github.com/bde-labs/stock-plan-check/discussions. Run `bash check` before you send a pull request.
