"""Generates 00_dax_validation.ipynb (run: python build_notebook.py, then python run_notebook.py)."""
import nbformat as nbf
from pathlib import Path

nb = nbf.v4.new_notebook()
nb.metadata["kernelspec"] = {"name": "bfl-py312", "display_name": "Python 3.12 (Best-Fit Line)", "language": "python"}
nb.metadata["language_info"] = {"name": "python"}
C = []
md = lambda s: C.append(nbf.v4.new_markdown_cell(s.strip()))
code = lambda s: C.append(nbf.v4.new_code_cell(s.strip()))

md("""
# 00 — DAX Validation: every measure, proved in Python

**Goal.** Provide programmatic proof that every DAX measure in the Best-Fit Line semantic model calculates identically from the raw offline data (Phases 1-2) and from the imported Python outputs (Phase 4: Zip Analytics, Fee Analytics, BF Results, BF Test Results, Model Coefficients).

**Method.**
1. *Reference values* — `run_reference.ps1` executed 26 test grains (`grains.py` → `reference/queries/*.dax`) against the model open in Power BI Desktop and saved full-precision results with a SHA-256 manifest.
2. *Pipeline* — `pipeline.py` rebuilds every model table from `_Data/raw` with the model's Power Query steps, data types and calculated columns.
3. *Engine* — `dax_engine.py` re-implements all 98 measures with DAX semantics (filter propagation, blank members, ALLSELECTED, BLANK arithmetic, Fixed Decimal rounding, LINESTX, FORMAT).
4. *Reconciliation* — every cell is compared; numbers pass at a relative tolerance of 1e-9 (absolute floor 1e-12), text, dates and BLANK must match exactly.

**Done when:** all 98 measures are covered and 100% of cells pass.
""")
code("""
import hashlib, json, time, datetime as dt
from pathlib import Path
import pandas as pd
import build_catalog, grains, pipeline, dax_engine, validate

pd.set_option("display.width", 200); pd.set_option("display.max_colwidth", 80)
HERE = Path.cwd(); REF = HERE / "reference"; RES = HERE / "results"; RES.mkdir(exist_ok=True)
sha = lambda p: hashlib.sha256(Path(p).read_bytes()).hexdigest().upper()
print("Run started", dt.datetime.now().isoformat(timespec="seconds"))
""")
md("## 1. Measure catalogue (parsed from the saved TMDL, not from memory)")
code("""
build_catalog.main()
catalog = pd.read_json(HERE / "measures_catalog.json")
tmdl = HERE.parent / "PBIReport.SemanticModel" / "definition" / "tables" / "_Measures.tmdl"
print("TMDL SHA-256:", sha(tmdl))
catalog.groupby("folder").size().rename("measures").to_frame()
""")
md("## 2. Reference integrity\nThe queries must be exactly those generated from `grains.py`, and every reference file must match its manifest hash.")
code("""
manifest = pd.read_csv(REF / "_manifest.csv")
checks = []
for c in grains.CASES:
    qfile = REF / "queries" / f"{c['id']}.dax"
    row = manifest.set_index("id").loc[c["id"]]
    checks.append(dict(case=c["id"], rows=row["rows"],
                       query_unchanged_since_run=sha(qfile) == row["query_sha256"],
                       query_matches_spec=qfile.read_text(encoding="utf-8").replace("\\r\\n", "\\n") == grains.to_dax(c),
                       csv_matches_manifest=sha(REF / f"{c['id']}.csv") == row["sha256"]))
integrity = pd.DataFrame(checks)
assert integrity[["query_unchanged_since_run", "query_matches_spec", "csv_matches_manifest"]].all().all(), integrity
print(f"{len(integrity)} reference files verified; extracted {manifest['executed_utc'].min()} to {manifest['executed_utc'].max()} UTC")
integrity.head(26).T
""")
md("## 3. Rebuild the model tables from the offline extracts")
code("""
t0 = time.time(); model = pipeline.build()
print(f"pipeline built in {time.time()-t0:.0f}s")
base = pd.DataFrame([
    ("Subscribers rows", model.checks["Subscribers"], 5068035),
    ("Orders rows", model.checks["Orders"], 192983),
    ("OrderLines rows", model.checks["OrderLines"], 286017),
    ("ZipCensus rows", model.checks["ZipCensus"], 32989),
    ("ZipCensus columns (24 kept + Orders (All Time))", model.checks["ZipCensus columns"], 25),
    ("Revenue ($)", model.checks["Revenue"], 13708896.30),
    ("Units sold", model.checks["Units Sold"], 435384),
    ("2004-05 cohort", model.checks["Cohort"], 2405526),
    ("First-year stops in cohort", model.checks["First-Year Stops (cohort)"], 654742),
], columns=["check", "python", "power_bi"])
base["match"] = base["python"] == base["power_bi"]
assert base["match"].all()
base
""")
md("""
## 4. DAX behaviours reproduced by the engine
| Behaviour | Where it matters | How the engine handles it |
|---|---|---|
| Blank member of a dimension | 181 subscribers without StartDate (Calendar), 6,513 orders without a census zip, 3,424 orders without a customer | A virtual blank row per dimension; fact rows with unmatched keys belong to it; it appears as a BLANK group in SUMMARIZECOLUMNS |
| Empty string ≠ BLANK | Customers[Gender] holds "" for 16,204 orders | Text fields keep ""; only missing numbers/dates are BLANK |
| Single-direction relationships | Products filter does not reach Orders, so Revenue ignores product slicers | Dimension → fact and Orders → OrderLines only |
| ALLSELECTED / shadow filters | Regression measures evaluate over the slicer selection, not the visual row | Outer (filter-argument) filters kept separately and restored |
| Marked date table | DATESINPERIOD on Calendar[Date] replaces all Calendar filters | Moving averages remove Calendar filters before applying the window |
| Fixed Decimal (currency) | UnitPrice, TotalPrice, FullPrice, census incomes | Exact 4-dp sums; AVERAGE and currency ÷ integer rounded half away from zero; double × currency → currency rounded to 4 dp (verified with probe queries) |
| LINESTX with a constant predictor | Fee-group fits if a selection ever holds one fee | Slope 0, intercept = mean(y), R² 0, SE 0 — as Power BI returns (price fits now return BLANK instead, D1) |
| 1:1 bidirectional relationships (Phase 4) | Zip Analytics ↔ ZipCensus, Fee Analytics ↔ Fee Groups | Filters flow both ways; each table is in the other's expanded table (ALLSELECTED/REMOVEFILTERS clear both); the dimension's blank member is shared |
| BLANK arithmetic and DIVIDE | Residuals, scenario measures, headlines | BLANK = 0 in + − and comparisons; BLANK × x = BLANK; DIVIDE → BLANK on 0/BLANK |
| FORMAT() | Seven narrative measures | Patterns used by the model, rounding half away from zero |
""")
md("## 5. Reconcile every cell")
code("""
engine = dax_engine.Engine(model)
t0 = time.time()
cells, scorecard = validate.run_all(engine)
print(f"reconciled {len(cells):,} cells in {time.time()-t0:.0f}s")
scorecard["pass_rate"] = scorecard["passed"] / scorecard["cells"]
scorecard
""")
md("## 6. Coverage by measure")
code("""
cov = (cells.groupby("measure").agg(cases=("case", "nunique"), cells=("passed", "size"), passed=("passed", "sum"),
                                     max_abs_diff=("abs_diff", "max")).reset_index())
cov = catalog[["name", "folder"]].rename(columns={"name": "measure"}).merge(cov, on="measure", how="left").fillna({"cases": 0, "cells": 0, "passed": 0})
cov["pass_rate"] = cov["passed"] / cov["cells"]
print(f"measures covered: {(cov['cells'] > 0).sum()} / {len(cov)};  measures at 100%: {(cov['pass_rate'] == 1).sum()}")
cov.groupby("folder").agg(measures=("measure", "size"), cells=("cells", "sum"), passed=("passed", "sum"), worst_rate=("pass_rate", "min"))
""")
md("## 7. Discrepancy log and remediation log")
code("""
discrepancies = cells[~cells["passed"]]
print("discrepancies:", len(discrepancies))
remediation = pd.DataFrame([
    ("R1", "Python engine", "Blank-member rows (BLANK Year, Stab, Gender groups) did not align: BLANK was converted to NaN", "Treat NaN as BLANK in comparisons; blank members built per dimension", "Fixed"),
    ("R2", "Python engine", "Customers[Gender] empty strings were read as BLANK", "Pipeline keeps empty text as \\"\\" (Power BI shows a separate \\"\\" group)", "Fixed"),
    ("R3", "Python pipeline", "Extract writes 0.5 as '.5000'", "Fixed Decimal parser accepts a missing leading digit", "Fixed"),
    ("R4", "Python engine", "Expected Units differed by 0.00066 at grand total", "DAX types double × currency as currency (4 dp); b1 × [@x] rounded per month (probe-verified)", "Fixed"),
    ("R5", "Python engine", "Constant-price slices (FREEBIE, BOOK $148) returned NaN in Python", "Replicate LINESTX: slope 0, intercept mean, R² 0, SE 0", "Fixed"),
    ("R6", "Tolerance", "Units Residual (≈ −0.00066) is a difference of two values near 435,384", "Difference measures judged relative to their larger operand (cancellation)", "Documented"),
    ("R7", "Python engine", "First/Last Start Date recomputed on every call (194s for one grain)", "Filter-independent measures cached as constants", "Fixed"),
    ("D1", "DAX logic (approved 14 Nov 2026)", "Price Slope / R² / Elasticity returned 0 when price never varies (FREEBIE at $0, BOOK at $148), which reads as 'price has no effect'", "Price Slope, Intercept, R², SE and Elasticity now BLANK unless >= 3 months and the average price varies; dependants (Expected Units, errors, deciles) blank too; Python engine mirrored; references regenerated", "Applied"),
    ("R8", "Python engine (Phase 4)", "Tier and fee-band rows refitted the national lines in Python but not in Power BI", "1:1 relationships put each table in the other's expanded table: ALLSELECTED / REMOVEFILTERS on ZipCensus or Fee Groups also clear Zip Analytics / Fee Analytics", "Fixed"),
    ("R9", "Python engine (Phase 4)", "Power BI showed a BLANK Zip Analytics[Tier] row", "The ZipCensus blank member (orders without a census zip) is shared through the 1:1 relationship", "Fixed"),
    ("D2", "DAX performance (note)", "All 169 census X×Y combinations nationally take 260s in one query; one combination (a report visual) ≈ 1.5s", "No change needed for the report; revisit if a grid visual is designed", "Noted"),
], columns=["id", "classification", "finding", "action", "status"])
remediation
""")
md("## 8. Export audit results")
code("""
scorecard.to_csv(RES / "scorecard.csv", index=False)
cov.to_csv(RES / "measure_coverage.csv", index=False)
discrepancies.to_csv(RES / "discrepancy_log.csv", index=False)
remediation.to_csv(RES / "remediation_log.csv", index=False)
cells.astype({"powerbi": str, "python": str}).to_csv(RES / "cell_results.csv.gz", index=False, compression="gzip")
integrity.to_csv(RES / "reference_integrity.csv", index=False)
summary = dict(run_utc=dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"), tmdl_sha256=sha(tmdl),
               measures=len(catalog), measures_covered=int((cov["cells"] > 0).sum()), cases=len(scorecard),
               cells=int(len(cells)), passed=int(cells["passed"].sum()), failed=int((~cells["passed"]).sum()),
               tolerance="|py - pbi| <= 1e-9 * max(|py|, |pbi|, operand) + 1e-12; exact for text, dates, BLANK")
(RES / "summary.json").write_text(json.dumps(summary, indent=1), encoding="utf-8")
man = pd.DataFrame([dict(file=p.name, bytes=p.stat().st_size, sha256=sha(p)) for p in sorted(RES.iterdir()) if p.name != "_manifest.csv"])
man.to_csv(RES / "_manifest.csv", index=False)
summary
""")
md("## 9. Conclusion")
code("""
assert summary["measures_covered"] == summary["measures"] == len(catalog)
assert summary["failed"] == 0
print(f"PASS: {summary['passed']:,} of {summary['cells']:,} cells across {summary['cases']} grains; "
      f"all {summary['measures']} measures covered with zero variance beyond 1e-9.")
""")
md("""
**Result.** Every DAX measure in the model is reproduced from the raw offline data by an independent Python implementation, at every tested grain, within a relative tolerance of 1e-9. No DAX logic defect affected the numbers; one presentation issue (D1, zero slopes for never-varying prices) was fixed with approval and re-validated.

**Re-run protocol.** After any measure change: `python grains.py` → `run_reference.ps1` (Power BI Desktop open) → `python run_notebook.py`.
""")
nb.cells = C
out = Path(__file__).resolve().parent / "00_dax_validation.ipynb"
nbf.write(nb, out)
print("wrote", out)
