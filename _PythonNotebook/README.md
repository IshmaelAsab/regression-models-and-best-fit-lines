# _PythonNotebook — The Best-Fit Line analytics

Phase 3 of the solution: the analytics techniques from the plan, as reproducible notebooks on the offline extracts in
`../_Data/raw` (no database connection). Every notebook follows **Introduction & Hypotheses → Review → Methodology →
Analysis → Conclusion → Recommendations**, with decision rules fixed in the plan and data caveats.

## Notebooks

| # | Notebook | Techniques | Hypotheses | Verdict |
|---|---|---|---|---|
| 01 | `01_data_preparation` | Layers from the SQL listing rules; reconciliation to Power BI | — | 10/10 totals and 11/11 grain checks equal Power BI |
| 02 | `02_method_crosschecks` | SQL formula vs numpy vs statsmodels vs DAX (T28) | — | Every regression identical (< 1e-12) |
| 03 | `03_demand_rhythm` | Moving averages, day-of-week index, negative-binomial GLM, STL, level shifts (T01–T04) | H1 | Supported |
| 04 | `04_relationship_discipline` | OLS, LOWESS, Spearman, deciles, Huber, spline, state replication (T05–T09) | H2 | Rejected |
| 05 | `05_market_penetration` | Single/multiple regression, standardised β, VIF, CV, WLS, Poisson offset, Moran's I, target list (T10–T15) | H3, H4, H9 | Supported ×3 |
| 06 | `06_price_volume` | Price-frequency map, OLS and log-log elasticity with HAC errors and controls (T16–T18) | H5 | Partly supported |
| 07 | `07_fee_retention` | OLS vs WLS, Wilson, empirical Bayes, bootstrap, logistic (out of time), Kaplan–Meier, scenario (T22–T27) | H7, H8 | Supported ×2 |
| 08 | `08_model_quality` | Decile lift in and out of time, diagnostics, model scorecard (T19–T21) | H6 | Supported |
| 09 | `09_powerbi_exports` | Consolidated, checksummed exports for Phase 4 | — | Keys, sort orders and totals verified |

## Layout

| Path | Contents |
|---|---|
| `bflib/` | Shared library: `config` (paths, palette, definitions), `io` (extracts, parquet, checksummed CSV), `prep` (layers), `regress` (statistics), `viz` (chart standard and layout check), `report` (hypothesis register) |
| `_build/` | Notebook definitions (`nbNN_*.py`); `run_notebooks.py` regenerates and executes them |
| `_Data/` | Parquet layers, data dictionary, intermediate results (`nbNN_*.parquet`), hypothesis register |
| `outputs/` | `zip_analytics.csv`, `fee_analytics.csv`, `bf_results.csv`, `bf_test_results.csv`, `model_coefficients.csv`, `data_dictionary.csv`, `_manifest.csv` (rows, SHA-256) |
| `images/` | Every figure as `NN_name.png` |

## Run

```bash
python run_notebooks.py --clean
```

Use `C:\Python\Python312\python.exe` (packages in `requirements.txt`). `--clean` deletes `_Data`, `outputs` and
`images` and rebuilds everything from the raw extracts; `python run_notebooks.py 05 07` runs selected notebooks. A
project-local Jupyter kernelspec is created in `.jupyter/`, so no user-level settings change.

## Standards

* Fixed seed (20261114); shared functions only in `bflib`; effect sizes with every test; assumption gate with robust,
  weighted, count or bootstrap alternatives; out-of-sample checks for predictive models.
* Charts: validated Okabe-Ito order (worst colour-blind ΔE 9.6, normal-vision ΔE 20; contrast warning handled by
  labels and legends), one value axis, direct labels or legends, red only for alerts and teal for favourable results.
  `viz.save` refuses to save a figure with a missing title or axis label, overlapping text or clipped text.

## Deviations from the plan

* **Q9 holdout for H8:** trained on 2004 starts and tested on 2005 starts, because 2006 starts have no complete first
  year before the data end (28 Dec 2006).
* **Target-list model:** the household-weighted linear model is best on the chapter universe, but with zero-order zips
  it predicts negative penetration for a third of zips; the Poisson model with a household offset scores the list.
