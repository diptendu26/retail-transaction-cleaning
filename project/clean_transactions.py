#!/usr/bin/env python3
"""Clean retail transaction records (synthetic practice data).

Usage: python clean_transactions.py <input.csv> <output_dir>
Raw input is never modified. Outputs written to <output_dir>:
  clean_transactions.csv, quarantine_rows.csv, quality_log.csv, quality_summary.txt
Exit codes: 0 ok, 2 input missing/empty/unreadable.
"""
import csv, os, re, sys
from datetime import datetime

EXPECTED = ["order_id","date","region","category","quantity","unit_price","unit_cost","returned"]
ID_RE = re.compile(r"^ORD-\d{4}$")

class InputError(Exception):
    pass

def read_rows(path):
    if not os.path.isfile(path):
        raise InputError(f"input file not found: {path}")
    if os.path.getsize(path) == 0:
        raise InputError("input file is empty (0 bytes)")
    with open(path, newline="", encoding="utf-8-sig") as f:
        rd = csv.DictReader(f)
        if rd.fieldnames != EXPECTED:
            raise InputError(f"unexpected header: {rd.fieldnames}")
        rows = [dict(r, _src_row=i) for i, r in enumerate(rd, start=2)]  # line 1 = header
    if not rows:
        raise InputError("input has a header but no data rows")
    return rows

def parse_date(s):
    s = (s or "").strip()
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", s):
        return None
    try:
        return datetime.strptime(s, "%Y-%m-%d").date().isoformat()
    except ValueError:
        return None

def positive_number(s, integer=False):
    s = (s or "").strip()
    if s == "":
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    if v <= 0 or v != v:
        return None
    if integer and v != int(v):
        return None
    return int(v) if integer else v

def clean(rows):
    """Return (accepted, quarantined, duplicates, log_entries)."""
    seen, accepted, quarantined, dups, log = set(), [], [], [], []
    for r in rows:
        key = tuple(r[c] for c in EXPECTED)
        if key in seen:                       # exact duplicate -> keep first only
            dups.append(r)
            log.append((r["_src_row"], r["order_id"], "duplicate_exact", "removed (first copy kept)", ""))
            continue
        seen.add(key)

        reasons = []
        if not ID_RE.match(r["order_id"]):
            reasons.append("invalid_order_id")
        d = parse_date(r["date"])
        if d is None:
            reasons.append("invalid_date")
        price = positive_number(r["unit_price"])
        if (r["unit_price"] or "").strip() == "":
            reasons.append("missing_unit_price")
        elif price is None:
            reasons.append("invalid_unit_price")
        qty = positive_number(r["quantity"], integer=True)
        if qty is None:
            reasons.append("invalid_quantity")
        cost = positive_number(r["unit_cost"])
        if cost is None:
            reasons.append("invalid_unit_cost")
        if (r["returned"] or "").strip() not in ("0", "1"):
            reasons.append("invalid_returned_flag")

        if reasons:
            q = dict(r); q["reason"] = ";".join(reasons)
            quarantined.append(q)
            log.append((r["_src_row"], r["order_id"], "quarantined", q["reason"], r["date"] if "invalid_date" in reasons else ""))
            continue

        cat_raw = r["category"]
        cat = cat_raw.strip().title()
        if cat != cat_raw:
            log.append((r["_src_row"], r["order_id"], "category_normalised", f"{cat_raw!r} -> {cat!r}", ""))
        returned = int(r["returned"])
        revenue = "" if returned == 1 else f"{qty*price:.2f}"
        accepted.append({
            "order_id": r["order_id"].strip(), "date": d, "region": r["region"].strip(),
            "category": cat, "quantity": qty, "unit_price": f"{price:g}",
            "unit_cost": r["unit_cost"].strip(), "returned": returned, "revenue": revenue,
        })
    return accepted, quarantined, dups, log

def write_csv(path, header, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=header, extrasaction="ignore")
        w.writeheader(); w.writerows(rows)

def run(inp, outdir):
    os.makedirs(outdir, exist_ok=True)
    rows = read_rows(inp)
    acc, qua, dup, log = clean(rows)
    assert len(rows) == len(acc) + len(qua) + len(dup), "reconciliation failed"
    write_csv(os.path.join(outdir, "clean_transactions.csv"), EXPECTED + ["revenue"], acc)
    write_csv(os.path.join(outdir, "quarantine_rows.csv"), ["_src_row"] + EXPECTED + ["reason"], qua)
    with open(os.path.join(outdir, "quality_log.csv"), "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f); w.writerow(["source_line","order_id","action","detail","raw_value"]); w.writerows(log)
    counts = {}
    for l in log: counts[l[2]] = counts.get(l[2], 0) + 1
    qreasons = {}
    for q in qua:
        for x in q["reason"].split(";"): qreasons[x] = qreasons.get(x, 0) + 1
    rev = sum(float(a["revenue"]) for a in acc if a["revenue"])
    summ = [
        f"input_rows            : {len(rows)}",
        f"exact_duplicates      : {len(dup)}",
        f"quarantined           : {len(qua)}  {qreasons}",
        f"accepted (clean CSV)  : {len(acc)}",
        f"reconciliation        : {len(rows)} = {len(acc)} + {len(dup)} + {len(qua)} -> {'OK' if len(rows)==len(acc)+len(dup)+len(qua) else 'MISMATCH'}",
        f"categories normalised : {counts.get('category_normalised',0)}",
        f"returned (accepted)   : {sum(a['returned'] for a in acc)} (revenue left blank)",
        f"non-returned revenue  : {rev:,.2f}",
    ]
    text = "\n".join(summ)
    with open(os.path.join(outdir, "quality_summary.txt"), "w") as f: f.write(text + "\n")
    return text

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__); sys.exit(1)
    try:
        print(run(sys.argv[1], sys.argv[2]))
    except InputError as e:
        print(f"ERROR: {e}"); sys.exit(2)
