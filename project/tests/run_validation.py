"""Runs validation cases and writes validation_results.csv with OBSERVED values.
Synthetic test inputs are created in tests/synthetic/ (labelled synthetic)."""
import csv, os, subprocess, sys, shutil
import pandas as pd
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.chdir(ROOT)
S = "tests/synthetic"; os.makedirs(S, exist_ok=True); os.makedirs("evidence", exist_ok=True)
H = "order_id,date,region,category,quantity,unit_price,unit_cost,returned\n"
def sh(args): 
    p = subprocess.run([sys.executable, "clean_transactions.py"] + args, capture_output=True, text=True)
    return p.returncode, (p.stdout + p.stderr).strip()
results = []

# T01 normal: raw file, compared against an independent pandas computation
rc, out = sh(["input/retail-sales-raw.csv", "output"])
raw = pd.read_csv("input/retail-sales-raw.csv", dtype=str, keep_default_na=False)
dedup = raw.drop_duplicates(keep="first")
bad_date = pd.to_datetime(dedup.date, format="%Y-%m-%d", errors="coerce").isna()
bad_price = dedup.unit_price.str.strip() == ""
exp_q = int((bad_date | bad_price).sum()); exp_dup = len(raw) - len(dedup); exp_acc = len(dedup) - exp_q
cl = pd.read_csv("output/clean_transactions.csv", dtype=str, keep_default_na=False)
qr = pd.read_csv("output/quarantine_rows.csv", dtype=str, keep_default_na=False)
ok = (len(cl), len(qr), exp_dup) == (exp_acc, exp_q, 25) and rc == 0
ok &= cl.order_id.is_unique and not cl.category.str.contains(r"^\s|\s$").any()
ok &= sorted(cl.category.unique()) == ["Accessories","Electronics","Home","Office"]
nr = cl[cl.returned == "0"]
ok &= (nr.revenue.astype(float) == nr.quantity.astype(int) * nr.unit_price.astype(float)).all()
ok &= (cl[cl.returned == "1"].revenue == "").all()
obs1 = f"exit={rc}; clean={len(cl)}, quarantined={len(qr)}, duplicates removed={exp_dup}; order_id unique={cl.order_id.is_unique}; revenue==qty*price for all {len(nr)} non-returned rows"
open("evidence/T01_run.txt","w").write(out + "\n")
results.append(("T01","Normal input: retail-sales-raw.csv (525 rows)",
  "Independent pandas count: 525 rows -> 25 exact dups removed, 17 quarantined (invalid date / missing price), 483 clean; categories trimmed to 4 labels; unique order_id; revenue=qty*price for non-returned",
  obs1, "PASS" if ok else "FAIL", "evidence/T01_run.txt; output/quality_summary.txt"))

# T02 missing / empty input: missing file, 0-byte file, header-only file
open(f"{S}/empty.csv","w").close(); open(f"{S}/header_only.csv","w").write(H)
cases = {"missing": "tests/synthetic/does_not_exist.csv", "empty": f"{S}/empty.csv", "header_only": f"{S}/header_only.csv"}
log = []; allok = True
for k, p in cases.items():
    rc, out = sh([p, "tests/out_t02_" + k]); log.append(f"[{k}] exit={rc} :: {out}")
    allok &= rc == 2 and out.startswith("ERROR:") and not os.path.exists(f"tests/out_t02_{k}/clean_transactions.csv")
open("evidence/T02_run.txt","w").write("\n".join(log) + "\n")
results.append(("T02","Missing or empty input (missing file, 0-byte file, header-only file)",
  "Each case exits with code 2 and a clear ERROR message; no clean CSV is produced; no traceback",
  " | ".join(l.split(" :: ")[0] + " " + l.split(" :: ")[1] for l in log), "PASS" if allok else "FAIL", "evidence/T02_run.txt"))

# T03 constraint violation: synthetic rows breaking documented constraints
open(f"{S}/violations.csv","w").write(H + "\n".join([
 "ORD-9001,2026-01-05,North,Home,2,100,60,0",      # valid control row
 "ORD-9002,2026-02-30,North,Home,2,100,60,0",      # impossible date
 "ORD-9003,2026-01-05,North,Home,-3,100,60,0",     # negative quantity
 "ORD-9004,2026-01-05,North,Home,2.5,100,60,0",    # fractional quantity
 "ORD-9005,2026-01-05,North,Home,2,0,60,0",        # zero price
 "ORD-9006,2026-01-05,North,Home,2,abc,60,0",      # non-numeric price
 "ORD-9007,05/01/2026,North,Home,2,100,60,0",      # non-ISO date format
 "ORD-9008,2026-01-05,North,Home,2,100,60,2",      # returned flag not 0/1
 "BAD-1,2026-01-05,North,Home,2,100,60,0",         # malformed order_id
 "ORD-9001,2026-01-05,North,Home,2,100,60,0",      # exact duplicate of control row
 "ORD-9010,2026-01-05,North, office ,1,50,20,0",   # untrimmed/lowercase category -> accepted+normalised
]) + "\n")
rc, out = sh([f"{S}/violations.csv", "tests/out_t03"])
q = pd.read_csv("tests/out_t03/quarantine_rows.csv", dtype=str, keep_default_na=False)
c = pd.read_csv("tests/out_t03/clean_transactions.csv", dtype=str, keep_default_na=False)
got = dict(zip(q.order_id, q.reason))
want = {"ORD-9002":"invalid_date","ORD-9003":"invalid_quantity","ORD-9004":"invalid_quantity","ORD-9005":"invalid_unit_price",
        "ORD-9006":"invalid_unit_price","ORD-9007":"invalid_date","ORD-9008":"invalid_returned_flag","BAD-1":"invalid_order_id"}
ok = got == want and list(c.order_id) == ["ORD-9001","ORD-9010"] and c.category.tolist()[1] == "Office" and rc == 0
open("evidence/T03_run.txt","w").write(out + "\n\nQUARANTINE:\n" + q[["order_id","reason"]].to_string(index=False) + "\n\nCLEAN:\n" + c.to_string(index=False) + "\n")
results.append(("T03","Constraint violation: 11 synthetic rows breaking documented rules (bad date, qty<=0 or fractional, price<=0 or non-numeric, non-ISO date, returned not 0/1, malformed ID) + 1 duplicate + 1 untrimmed category",
  "8 violating rows quarantined with the matching reason; duplicate removed; only ORD-9001 and ORD-9010 (category 'Office') reach the clean CSV; reconciliation 11 = 2 + 1 + 8",
  f"exit={rc}; quarantined={dict(got)}; clean={list(c.order_id)} category={c.category.tolist()[1]!r}", "PASS" if ok else "FAIL", "evidence/T03_run.txt"))

with open("validation_results.csv","w",newline="") as f:
    w = csv.writer(f); w.writerow(["test_id","test_case","expected","observed","pass_fail","evidence"]); w.writerows(results)
for r in results: print(r[0], r[4], "|", r[3][:200])
sys.exit(0 if all(r[4]=="PASS" for r in results) else 1)
