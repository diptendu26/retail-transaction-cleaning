# Clean Transaction Records: Retail Profitability (simulated)

> **All data is synthetic practice data** supplied with the Swynex task (`retail-sales-raw.csv`). It contains no real customer records, credentials or confidential files. Extra test inputs in `tests/synthetic/` are clearly labelled synthetic and created by me.

## Deliverables
| Required | File |
|---|---|
| Clean CSV | `output/clean_transactions.csv` |
| Quality log | `output/quality_log.csv` (row-level) and `output/quality_summary.txt` (counts and reconciliation) |
| Quarantined rows | `output/quarantine_rows.csv` (with reason) |
| Validation evidence | `validation_results.csv` (template format) and `evidence/T01-T03_run.txt` |
| Workflow | `clean_transactions.py`, `tests/run_validation.py` |

## Original-to-output workflow
```
input/retail-sales-raw.csv (read-only, never modified)
  1. exact-duplicate removal (keep first copy)       -> 25 rows removed
  2. strict validation of each remaining row          -> 17 rows quarantined
  3. trim and normalise category labels
  4. revenue = quantity x unit_price (non-returned)
  -> output/clean_transactions.csv (483 rows)
```
**Reconciliation: 525 input = 483 accepted + 25 duplicates + 17 quarantined.** The script asserts this on every run.

## How to reproduce
Python 3.8+ (standard library only for the cleaner; `pandas` only for the validation script).
```
python clean_transactions.py input/retail-sales-raw.csv output
python tests/run_validation.py        # regenerates validation_results.csv and evidence/
```

## Findings
| Issue | Raw count | Decision |
|---|---|---|
| Duplicate order IDs | 25 rows repeat an earlier `order_id` | **All 25 are exact copies** of an earlier row (no ID has conflicting content), so they were removed, keeping the first. |
| Invalid dates (`invalid-date`) | 12 rows | 10 quarantined; 2 were already duplicates removed in step 1. |
| Missing `unit_price` | 10 rows | 8 quarantined; 2 were already duplicates removed in step 1. |
| Category labels with trailing spaces or lowercase (`home `, `electronics `, ...) | 9 rows | Trimmed and title-cased to Accessories / Electronics / Home / Office (8 in the output; 1 was a removed duplicate). |
| Returned orders (`returned=1`) | 41 rows | Kept in the clean CSV; `revenue` left blank. |

Neither duplicates nor quarantined rows are silently dropped: every one is listed in `quality_log.csv`, and quarantined rows are kept in full in `quarantine_rows.csv`.

## Assumptions and decisions
1. **Duplicate = all 8 fields identical.** Matching amounts alone never trigger removal, as the learning guide requires.
2. **Dedupe happens before validation**, so a duplicate of a bad row is logged once as a duplicate and the original is quarantined.
3. **Dates must be strict `YYYY-MM-DD`** and a real calendar date (e.g. `2026-02-30` is rejected). Nothing is guessed or imputed.
4. **Missing prices are quarantined, not imputed.** Prices come from a small fixed list (80/120/250/450/900), but the price cannot be reliably inferred per row.
5. **Additional documented constraints** (none are violated by the raw file; they are exercised in T03): quantity is a positive integer, unit_price and unit_cost are positive numbers, `returned` is 0 or 1, `order_id` matches `ORD-####`.
6. **Revenue** = quantity x unit_price, only for `returned = 0`. Returned rows keep their data but have no revenue, so revenue is not overstated. Total non-returned revenue in the clean file: **699,180.00** (444 rows).
7. `unit_cost` is passed through unchanged (no issues found); margin is out of scope for this task.

## Validation summary (details in `validation_results.csv`)
| ID | Case | Result |
|---|---|---|
| T01 | Normal input, checked against an independent pandas calculation | PASS |
| T02 | Missing file, 0-byte file and header-only file give a clear error, exit code 2, and no output | PASS |
| T03 | 11 synthetic rows violating documented constraints are quarantined with the correct reason, with the duplicate removed and the category normalised | PASS |

Results above are copied from observed runs, not assumed.

## Limitations
- Quarantined rows (17) are excluded from the clean file; they could be recovered if a source system could supply the missing date or price.
- Only **exact** duplicates are removed. Same-ID rows with different content would be left in (and flagged for review), though none exist in this data.
- Category normalisation assumes only whitespace and case differ; a misspelling would be caught by the label check in T01 but not auto-corrected.
- The `region` field is trimmed but not validated against a fixed list (the data dictionary doesn't define one); all values seen are East/North/South/West.
- The data dictionary file supplied is `.xlsx`, while the learning guide mentions a `.csv`; I used the `.xlsx`.
