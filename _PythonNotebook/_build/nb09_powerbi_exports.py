from nb import SETUP, Notebook

nb = Notebook("09_powerbi_exports.ipynb")
nb.md("""
# 09 — Exports for Power BI

## Introduction
Phase 4 imports the Python results into the semantic model. This notebook consolidates them into a small set of
documented, checksummed CSV files in `outputs/`, shaped for Power BI:

| File | Grain | Use in Power BI |
|---|---|---|
| `zip_analytics.csv` | one row per census zip (32,989) | 1:1 with ZipCensus[zcta5]: expected orders, potential, tier (target list, map) |
| `fee_analytics.csv` | one row per monthly fee (51) | 1:1 with Fee Groups[Monthly Fee]: Wilson and empirical-Bayes rates, fitted lines, flags |
| `bf_results.csv` | long: result set × item × series | disconnected; every chart that plots a notebook result |
| `bf_test_results.csv` | one row per hypothesis (H1–H9) | verdict table and narrative |
| `model_coefficients.csv` | one row per model term | coefficient and odds-ratio visuals |
| `data_dictionary.csv` | one row per exported column | documentation |

| Check | Decision rule |
|---|---|
| E1 | Each key is unique; zip and fee keys match the model's tables |
| E2 | In `bf_results.csv` every item and every series text has exactly one sort order (Power BI sort-by-column rule) |
| E3 | Aggregates reconcile: zip expected orders = actual orders in the scored universe; fee subscribers = cohort |
""")
nb.md("""
## Review and methodology
Results come from the parquet files written by notebooks 03–08 (prefix `nbNN_`); nothing is recomputed here except
labels and sort keys. Ordinal items (days, deciles, fee bands, tiers, fee changes, months) keep their natural order;
other items sort alphabetically, so the same label sorts identically in every result set. Files are UTF-8, ISO dates,
and recorded with row counts and SHA-256 in `outputs/_manifest.csv`.
""")
nb.code(SETUP + """
R = lambda n: pd.read_parquet(DATA / f"{n}.parquet")
z = io.load_layer("zip_model")
""")
nb.md("## Analysis\n### zip_analytics.csv")
nb.code("""
scores = R("nb05_zip_scores")
TIERS = ["High potential", "Medium potential", "Low potential", "At or above expected"]
zip_out = z[["zcta5", "Stab", "households", "orders_all_time", "penetration", "in_chapter_universe", "in_all_zip_universe"]].merge(
    scores[["zcta5", "pen_hat", "expected_orders", "residual_orders", "potential_orders", "potential_rank", "tier"]], on="zcta5", how="left")
zip_out["tier"] = zip_out["tier"].fillna("Not scored (under 1,000 households or missing census data)")
zip_out["tier_sort"] = zip_out["tier"].map({t: i + 1 for i, t in enumerate(TIERS)}).fillna(9).astype(int)
zip_out = zip_out.rename(columns={"Stab": "state", "pen_hat": "expected_penetration"})
zip_out["actual_vs_expected"] = np.where(zip_out.expected_orders > 0, zip_out.orders_all_time / zip_out.expected_orders, np.nan)
assert zip_out.zcta5.is_unique and len(zip_out) == len(z)
sc = zip_out[zip_out.expected_orders.notna()]
print(f"{len(zip_out):,} zips; scored {len(sc):,}; expected {sc.expected_orders.sum():,.1f} vs actual {sc.orders_all_time.sum():,} orders")
zip_out.groupby(["tier_sort", "tier"]).agg(zips=("zcta5", "size"), potential=("potential_orders", "sum")).round(0)
""")
nb.md("### fee_analytics.csv")
nb.code("""
fg = R("nb07_fee_groups_scored")
fits = R("nb07_fee_fits").set_index("fit")
ols_ = fits.loc["OLS, every fee group counts equally (CP7/8)"]; wls_ = fits.loc["WLS, weighted by subscribers (CP9/10)"]
all_fees = pd.DataFrame({"monthly_fee": np.sort(io.read_raw("Subscribers", {"MonthlyFee": "float"}).MonthlyFee.dropna().unique())})
fee_out = all_fees.merge(fg, on="monthly_fee", how="left")
fee_out["expected_rate_ols"] = ols_["intercept"] + ols_["slope_per_$"] * fee_out.monthly_fee
fee_out["expected_rate_wls"] = wls_["intercept"] + wls_["slope_per_$"] * fee_out.monthly_fee
fee_out["has_cohort"] = fee_out.subscribers.notna()
fee_out["fee_band"] = prep.fee_band(fee_out.monthly_fee)
fee_out["in_dense_band"] = fee_out.monthly_fee.between(20, 60)
fee_out = fee_out.rename(columns={"stop_rate": "first_year_stop_rate", "stop_rate_cp9": "first_year_stop_rate_cp9", "stops_cp9": "first_year_stops_cp9"})
assert fee_out.monthly_fee.is_unique and len(fee_out) == 51 and fee_out.subscribers.sum() == 2405526
fee_out.head(8).round(4)
""")
nb.md("### bf_results.csv — every plotted result, long format")
nb.code("""
parts = []
def add(result_set, df, item, values, x=None, item_order=None):
    for s in values:
        d = pd.DataFrame({"result_set": result_set, "item": df[item].astype(str), "series": s, "value": df[s].astype(float)})
        d["x_value"] = df[x].astype(float).values if x else np.nan
        if item_order is not None:
            d["item_order"] = df[item_order].values
        parts.append(d)

DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
dow = R("nb03_dow_index").rename(columns={"mean": "mean_starts_per_day", "index": "dow_index"})
add("demand_dow_index_2004", dow, "dow", ["dow_index", "mean_starts_per_day"])
stab = R("nb03_dow_stability").melt(id_vars="year", value_vars=DOW, var_name="dow", value_name="index")
for yr, g in stab.groupby("year"):
    g = g.rename(columns={"index": f"index_{yr}"}); add("demand_dow_index_by_year", g, "dow", [f"index_{yr}"])
rr = R("nb03_dow_rate_ratios").rename(columns={"rate ratio vs Monday": "rate_ratio"})
add("demand_dow_rate_ratios", rr, "dow", ["rate_ratio", "ci_low", "ci_high"])
add("relationship_state_fits", R("nb04_state_fits"), "state", ["r2", "r", "spearman", "slope", "zips"])
pairs = R("nb04_census_pairs").assign(pair=lambda d: d.x + " vs " + d.y)
add("relationship_census_pairs", pairs, "pair", ["r", "r2", "spearman"])
add("relationship_mn_lowess", R("nb04_mn_lowess").reset_index(names="point"), "point", ["y"], x="x")
add("relationship_mn_moving_average_by_x", R("nb04_mn_ma_by_x").reset_index(names="point"), "point", ["y"], x="x")
dec = R("nb04_mn_deciles").assign(edu_decile=lambda d: d.edu_decile.astype(str))
add("relationship_mn_education_deciles", dec, "edu_decile", ["edu_median", "assist_median", "zips"])
add("penetration_model_comparison", R("nb05_model_comparison"), "model", ["cv_r2", "orders_gap_%"])
add("penetration_model_comparison_all_zip", R("nb05_model_comparison_all_zip"), "model", ["cv_r2", "orders_gap_%", "negative_predictions"])
betas = R("nb05_betas"); betas = betas[betas.model == "three predictors"]
add("penetration_standardised_betas", betas, "predictor", ["beta", "ci_low", "ci_high"])
add("penetration_state_potential", R("nb05_state_potential"), "Stab", ["potential", "orders", "expected", "actual_vs_expected"])
add("price_book20_models", R("nb06_book20_models"), "model", ["estimate", "ci_low", "ci_high", "p_value", "r2"])
add("price_elasticity_by_group", R("nb06_elasticity_by_group"), "group", ["elasticity", "ci_low", "ci_high", "r2", "months"])
pf = R("price_frequency").assign(cell=lambda d: d.GroupName + " $" + d.FullPrice.map("{:,.2f}".format))
add("price_frequency", pf, "cell", ["order_lines", "units"], x="FullPrice")
b20 = R("nb06_book20_fit").assign(month=lambda d: d.period.dt.strftime("%Y-%m"))
add("price_book20_months", b20, "month", ["avg_price", "units", "expected_units", "residual", "discount_mean"])
add("fee_fits", R("nb07_fee_fits").assign(points_per_10=lambda d: d["points_per_$10"]), "fit", ["slope_per_$", "intercept", "r2", "ci_low", "ci_high", "points_per_10"])
add("fee_sensitivity", R("nb07_sensitivity"), "variant", ["groups", "subscribers", "ols_slope", "ols_r2", "wls_slope"])
add("fee_odds_ratios", R("nb07_odds_ratios"), "driver", ["odds_ratio", "ci_low", "ci_high"])
km = R("nb07_km"); km = km[km.tenure <= 730]
for band, g in km.groupby("fee_band"):
    add("fee_survival_by_band", g.rename(columns={"survival": band}), "tenure", [band], x="tenure")
scen = R("nb07_scenario").assign(fee_change_label=lambda d: d.fee_change.map(lambda v: f"{v:+d}"))
add("fee_scenario", scen, "fee_change_label", ["scenario_avg_fee", "stop_rate_wls", "extra_stops_wls", "net_fee_revenue_wls", "extra_stops_logit_2005"], x="fee_change")
li, lo = R("nb08_lift_in_sample"), R("nb08_lift_out_of_time")
add("quality_lift_in_sample", li.assign(decile=li.decile.astype(str)), "decile", ["actual", "expected", "months"])
add("quality_lift_out_of_time", lo.assign(decile=lo.decile.astype(str)), "decile", ["actual", "predicted", "months"])
add("quality_diagnostics", R("nb08_diagnostics"), "model", ["r2", "breusch_pagan_p", "jarque_bera_p", "share_cooks_gt_4_over_n"])
add("quality_scorecard", R("nb08_scorecard"), "model", ["in_sample", "out_of_sample"])
res = pd.concat(parts, ignore_index=True)
print(f"{len(res):,} rows in {res.result_set.nunique()} result sets")
res.groupby("result_set").size().to_frame("rows")
""")
nb.md("### Sort orders (E2)")
nb.code("""
ORDINAL = {**{d: i for i, d in enumerate(DOW, 1)}, **{str(i): i for i in range(1, 11)},
           **{b: i for i, b in enumerate(["Up to $25", "$26-$35", "$36-$45", "$46-$60", "Over $60"], 1)},
           **{f"{v:+d}": 100 + v for v in range(-20, 21)}}
def sort_key(values, ordinal):
    vals = pd.Series(pd.unique(values))
    numeric = pd.to_numeric(vals, errors="coerce")
    keyed = {}
    others = sorted([v for v, n in zip(vals, numeric) if v not in ordinal and np.isnan(n)])
    for v, n in zip(vals, numeric):
        if v in ordinal: keyed[v] = ordinal[v]
        elif not np.isnan(n): keyed[v] = 1000 + n          # numeric labels (tenure, points) in numeric order
    keyed.update({v: 100000 + i for i, v in enumerate(others)})
    return keyed
ik = sort_key(res["item"], ORDINAL); sk = sort_key(res["series"], {})
res["item_sort"] = res["item"].map(ik); res["series_sort"] = res["series"].map(sk)
res["result_set_sort"] = res["result_set"].map({r: i for i, r in enumerate(pd.unique(res.result_set), 1)})
res = res.drop(columns=[c for c in ["item_order"] if c in res])
e2 = bool((res.groupby("item").item_sort.nunique() == 1).all() and (res.groupby("series").series_sort.nunique() == 1).all())
dup = res.duplicated(["result_set", "item", "series"]).sum()
print(f"E2 one sort order per item and per series: {e2}; duplicate keys: {dup}")
assert e2 and dup == 0
res = res[["result_set", "result_set_sort", "item", "item_sort", "series", "series_sort", "x_value", "value"]]
res.head()
""")
nb.md("### bf_test_results.csv and model_coefficients.csv")
nb.code("""
tests = report.register()
tests["verdict_sort"] = tests.verdict.map({"Supported": 1, "Partly supported": 2, "Rejected": 3})
tests["hypothesis_sort"] = tests.id.str[1:].astype(int)
coef = pd.concat([
    R("nb05_betas").rename(columns={"predictor": "term", "beta": "estimate"}).assign(model=lambda d: "Penetration standardised (" + d.model + ")"),
    R("nb05_scoring_coefficients").assign(model="Penetration Poisson scoring (all-zip)"),
    R("nb07_odds_ratios").rename(columns={"driver": "term", "odds_ratio": "estimate"}).assign(model="First-year stop logistic (odds ratio)"),
    R("nb06_book20_models").rename(columns={"model": "term"}).assign(model="BOOK $20 price models"),
], ignore_index=True)[["model", "term", "estimate", "ci_low", "ci_high", "se", "p_value", "rate_ratio"]]
assert tests.id.is_unique and set(tests.id) == {f"H{i}" for i in range(1, 10)}
tests[["id", "pillar", "verdict", "notebook"]]
""")
nb.md("### Write, document and checksum (E1, E3)")
nb.code("""
for df, name in [(zip_out, "zip_analytics"), (fee_out, "fee_analytics"), (res, "bf_results"), (tests, "bf_test_results"), (coef, "model_coefficients")]:
    io.export_csv(df, name)
dd = []
for name, df in [("zip_analytics", zip_out), ("fee_analytics", fee_out), ("bf_results", res), ("bf_test_results", tests), ("model_coefficients", coef)]:
    for c in df.columns:
        dd.append(dict(file=f"{name}.csv", column=c, dtype=str(df[c].dtype), non_null=int(df[c].notna().sum())))
dd = pd.DataFrame(dd)
io.export_csv(dd, "data_dictionary")
e1 = zip_out.zcta5.is_unique and fee_out.monthly_fee.is_unique and set(zip_out.zcta5) == set(z.zcta5)
e3 = abs(sc.expected_orders.sum() - sc.orders_all_time.sum()) < 1 and fee_out.subscribers.sum() == 2405526
assert e1 and e3
man = pd.read_csv(OUT / "_manifest.csv")
display(pd.DataFrame([("E1 keys", e1), ("E2 sort orders", e2), ("E3 reconciliation", e3)], columns=["check", "passed"]))
man
""")
nb.md("""
## Conclusion
| Check | Result |
|---|---|
| E1 | Zip and fee keys are unique and match the model's ZipCensus and Fee Groups tables |
| E2 | Every item and series label in `bf_results.csv` has exactly one sort order; no duplicate keys |
| E3 | Scored zips' expected orders equal actual orders; fee subscribers equal the 2,405,526 cohort |

## Recommendations for Phase 4
* Relate `zip_analytics[zcta5]` 1:1 (both directions) to `ZipCensus[zcta5]` and `fee_analytics[monthly_fee]` 1:1 to
  `Fee Groups[Monthly Fee]`; keep `bf_results`, `bf_test_results` and `model_coefficients` disconnected and filter each
  visual by `result_set`.
* Read the folder through one Power Query parameter; build the sort columns there (already present in the files).
* Re-run notebooks 01–09 (`python run_notebooks.py`) before each refresh of these tables.

**Data caveats:** `zip_analytics` leaves zips under 1,000 households unscored by design; `fee_analytics` holds all 51
fees but only the 33 with 2004–05 starts carry cohort statistics.
""")

if __name__ == "__main__":
    print(nb.write())
