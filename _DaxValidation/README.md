# _DaxValidation — every DAX measure proved in Python

Phase 2 of the Best-Fit Line solution. An independent Python re-implementation of every measure in
`PBIReport.SemanticModel` is reconciled, cell by cell, with results queried from the model in Power BI Desktop.

**Latest run (Phase 4, 15 Nov 2026):** 59,816 of 59,816 cells pass across 34 grains; 114 of 114 measures covered
(tolerance: |python − powerbi| ≤ 1e-9 × max(|python|, |powerbi|, operand) + 1e-12; exact for text, dates and BLANK).

## Files

| File | Purpose |
|---|---|
| `00_dax_validation.ipynb` | The audit notebook: catalogue → reference integrity → pipeline → reconciliation → scorecard → exports |
| `build_catalog.py` | Parses the saved TMDL into `measures_catalog.json` / `.csv` (name, folder, format, description, DAX) |
| `grains.py` | The 26 test grains (filters, group-by columns, measures); writes `reference/queries/*.dax` and `queries.dax` |
| `run_reference.ps1` | Runs the queries against the open model (ADOMD.NET) → `reference/<id>.csv`, `.types.json`, `_manifest.csv` |
| `pipeline.py` | Rebuilds every model table from `../_Data/raw` (and the Phase 4 tables from `../_PythonNotebook/outputs`) with the model's Power Query rules and calculated columns |
| `dax_engine.py` | Python equivalents of all 98 measures with DAX semantics |
| `validate.py` | Exact CSV reader, row alignment, cell comparison, tolerance rules |
| `build_notebook.py` | Generates the notebook (cells and narrative) |
| `run_notebook.py` | Executes the notebook top to bottom with a project-local kernel |
| `results/` | `summary.json`, `scorecard.csv`, `measure_coverage.csv`, `discrepancy_log.csv`, `remediation_log.csv`, `reference_integrity.csv`, `cell_results.csv.gz`, `_manifest.csv` |

## Re-run after any measure change

```bash
python build_catalog.py
```
```bash
python grains.py
```
```bash
powershell -NoProfile -ExecutionPolicy Bypass -File run_reference.ps1
```
```bash
python run_notebook.py
```

`run_reference.ps1` needs Power BI Desktop open with `PBIReport.pbip` (it finds the local port itself; pass `-Port` if
several models are open). Use `C:\Python\Python312\python.exe` (see `requirements.txt`). New measures must be added to a
grain in `grains.py`; the notebook fails if any measure is not covered.

## DAX behaviours the engine reproduces

Blank members (Calendar 181 subscribers without StartDate; ZipCensus 6,513 orders; Customers 3,424 orders), empty
strings distinct from BLANK, single-direction filters, ALLSELECTED shadow filters, marked-date-table DATESINPERIOD,
Fixed Decimal arithmetic (4-dp sums; AVERAGE and currency ÷ integer rounded half away from zero; double × currency →
currency rounded to 4 dp), LINESTX with a constant predictor (slope 0, intercept mean, R² 0, SE 0), BLANK arithmetic,
DIVIDE, and the FORMAT patterns used by the headlines.
