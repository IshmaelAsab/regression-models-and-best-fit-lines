# regression-models-and-best-fit-lines

These are techniques useful for investigating relationships between different numeric quantities.

**The Best-Fit Line** is a governed decision tool that uses linear regression to answer four recurring management
questions on the project's own data: *when* customers start (campaign timing), *where* the untapped markets are
(expansion), *how* price moves volume (discounting) and *what* the monthly fee does to first-year retention (fee setting).
It is delivered as a Power BI project (semantic model and leadership report), nine Python notebooks and an independent
Python re-implementation of every DAX measure.

This README is the hand-over runbook: what is where, how to refresh it, how to change it safely, and what to watch out for.

## Deliverables

| Deliverable | Location |
|---|---|
| Power BI project (semantic model + 11-page leadership report) | `PBIReport.pbip`, `PBIReport.SemanticModel\`, `PBIReport.Report\` |
| Decision-science report for senior management (Word + PDF) | `_doc\BestFitLine_Decision_Science_Report.*` |
| Master solution documentation (Word + PDF) | `_doc\BestFitLine_Solution_Documentation.*` |
| Living plan, decisions and delivery log (Word + PDF) | `_doc\BestFitLine_Solution_Plan.*` |
| Python analytics notebooks | `_PythonNotebook\` (see its `README.md`) |
| DAX validation suite | `_DaxValidation\` (see its `README.md`) |

## Folder map

| Folder | Contents |
|---|---|
| `_Data\raw\` | Offline extracts (9 TSV files) and `_manifest.csv` (rows, bytes, SHA-256). Input to Python and the validation. |
| `_Data\` | `run_extract.cmd` / `extract_sqlbook.ps1` (re-runnable export from SQL Server) and `build_manifest.py`. |
| `PBIReport.SemanticModel\definition\` | TMDL: 19 tables, 11 relationships, 114 measures in `_Measures`, parameter `PythonOutputsFolder`. |
| `PBIReport.Report\definition\` | PBIR report and the `CorporateRed` theme (`StaticResources\RegisteredResources`). |
| `_staging\build_report.py` | Generator for every report page and visual (checks every field against the saved TMDL). |
| `_PythonNotebook\` | Notebooks 01-09, library `bflib`, `_build\` notebook definitions, `outputs\` (CSV for Power BI), `images\`. |
| `_DaxValidation\` | Measure catalogue, reference DAX queries and results, Python engine (`pipeline.py`, `dax_engine.py`), scorecard. |
| `_doc\build\` | Document generators (`build_plan.js`, `collect_master.py`, `build_master.js`, `collect_decision.py`, `finalize_word.ps1`) and their images. |
| `_backup\` | Folder copy and zip taken before every phase that changed the model or report. |

## Environment

* Power BI Desktop (PBIP with TMDL and PBIR enabled).
* Python **3.12** at `C:\Python\Python312\python.exe` with the packages in `_PythonNotebook\requirements.txt`
  (the default Python on this machine has no pandas).
* Node.js with the local `docx` package in `_doc\build\node_modules` (`npm install` in `_doc\build` to restore).
* Microsoft Word for the field update of the documents; `powerbi-report-author` CLI for report validation and preview.

## Maintenance

| Task | How | When |
|---|---|---|
| Refresh the source data | `_Data\run_extract.cmd` (export from SQL Server to `_Data\raw`), then `python _Data\build_manifest.py`; in Power BI Desktop refresh the model (source tables come from SQL Server, database SQLBook) and save | On each data load |
| Refresh the Python results | `python _PythonNotebook\run_notebooks.py --clean` (all notebooks from the raw extracts, ~4 min, must end with zero errors and warnings); then in Desktop refresh only Zip Analytics, Fee Analytics, BF Results, BF Test Results and Model Coefficients; review the hypothesis verdicts | Monthly or quarterly, and after every data load |
| Re-validate the measures | In `_DaxValidation`: `python build_catalog.py` → `python grains.py` → `run_reference.ps1` (Desktop open) → `python run_notebook.py`; the scorecard must show 0 failures | After any measure or relationship change, and after a refresh |
| Change the model | Back up to `_backup\<change>_before_<yyyymmdd>\` first; model-logic changes need approval. Edit live with Desktop open and **save immediately** (Ctrl+S), or edit TMDL offline with Desktop **closed**; then confirm the TMDL on disk and re-validate | As needed |
| Change the report | Edit `_staging\build_report.py`, run it, then `powerbi-report-author validate PBIReport.Report` (0 errors). Reload in Desktop; brand-new pages need Desktop closed **without saving** and reopened | As needed |
| Update the documents | In `_doc\build`: `node build_plan.js` (plan; bump the version and delivery log) / `python collect_master.py && node build_master.js` / `python collect_decision.py && node build_master.js decision_content.json BestFitLine_Decision_Science_Report`; then `powershell -File finalize_word.ps1 <name>` to update contents and captions, and export the PDF from Word (File → Export → Create PDF/XPS, bookmarks from headings) | After any change to the model, report or findings |

## Lessons learned and gotchas

* **Save after live edits.** Live model edits exist only in Desktop memory until Ctrl+S; always confirm the TMDL on disk.
* **Close Desktop before offline TMDL or PBIR edits,** and never save from Desktop while files are being generated: a
  save writes Desktop's in-memory copy over the files.
* **New report pages need a reopen.** A preview reload updates existing pages but does not add brand-new ones; close
  Desktop without saving and reopen the `.pbip`.
* **Unique visual keys.** Visual names in the generator are hashes of page and visual keys; a repeated key silently
  replaces a visual (the generator now refuses duplicates).
* **Sort keys belong in Power Query,** not DAX calculated columns (a calculated sort column cannot reference the column
  it sorts).
* **1:1 relationships expand both ways.** With Zip Analytics ↔ ZipCensus and Fee Analytics ↔ Fee Groups, `ALLSELECTED`
  or `REMOVEFILTERS` on one table also clears the other, and the blank member is shared.
* **Fixed-decimal arithmetic.** Currency × double rounds to 4 decimals and currency ÷ integer rounds half away from zero;
  the Python engine reproduces this to reconcile to 1e-9.
* **`LINESTX` is slow on 33k zips** (≈ 1 s per fit); zip-level lines use centred sufficient statistics instead.
* **Weight your lines.** Unweighted fee groups give R² 0.001; weighted by subscribers R² 0.33. Small groups must not get
  an equal vote.
* **A significant slope is not a useful line.** Judge R², shape (deciles, smoothers) and out-of-sample performance, not
  p-values.
* **Linear models can predict negative counts.** Zip scoring uses a Poisson model with a household offset.
* **Rank, don't forecast.** The price line ranks months well out of time but over-predicts levels; never present a single
  forecast number from it.
* **Word automation:** field and contents updates work through `finalize_word.ps1`, but automated PDF export hangs on
  this machine; export PDFs manually from Word.
* **Ask before changing model logic, and back up before every change.**
