from nb import SETUP, Notebook

nb = Notebook("02_method_crosschecks.ipynb")
nb.md("""
# 02 — Method cross-checks: one line, four routes

## Introduction and hypotheses
The reference chapter computes best-fit lines by hand in SQL (sufficient statistics and, for two predictors, explicit
matrix algebra). The report computes them in DAX and the notebooks in statsmodels. Before any finding is trusted, every
regression must give the same answer by every route.

| ID | Check | Decision rule |
|---|---|---|
| X1 | Every regression in the solution agrees across the SQL formula, numpy least squares, statsmodels and Power BI | Max relative difference ≤ 1e-9 for slope, intercept and R² |
| X2 | Supporting statistics computed in both tools (Wilson interval, NTILE deciles) agree | Max relative difference ≤ 1e-9; identical decile membership |
""")
nb.md("""
## Review
CP3, CP5, CP9, CP11 and CP12 are the regression listings. CP12 is the most error-prone: the chapter itself notes that a
small copy error changes the result, so it is replicated literally (cofactors and determinant) and checked against two
modern solvers.
""")
nb.md("""
## Methodology
For each fit: (1) the SQL formula from the listing (`bflib.regress.sql_ols / sql_wls / sql_two_predictors`); (2) numpy
`lstsq` on the design matrix; (3) statsmodels OLS/WLS; (4) the Power BI measure value from the Phase 2 reference files.
Relative difference = |a − b| / max(|a|, |b|).
""")
nb.code(SETUP)
nb.md("## Analysis")
nb.code("""
z, f, b = io.load_layer("zip_model"), io.load_layer("fee_groups"), io.load_layer("book20_monthly")
mn = z[z.Stab == "MN"].dropna(subset=["pctBachelorsormore", "pctNumHHPubAssist"])
u = z[z.in_chapter_universe].dropna(subset=["MedianHHInc", "pctBachelorsormore", "pctNumHHPubAssist"])

def routes(name, x, y, w=None, dax=None):
    sql = rg.sql_ols(x, y) if w is None else rg.sql_wls(x, y, w)
    X = np.column_stack([np.ones(len(x)), np.asarray(x, float)])
    if w is None:
        beta = np.linalg.lstsq(X, np.asarray(y, float), rcond=None)[0]
    else:
        sw = np.sqrt(np.asarray(w, float)); beta = np.linalg.lstsq(X * sw[:, None], np.asarray(y, float) * sw, rcond=None)[0]
    df = pd.DataFrame({"x": np.asarray(x, float), "y": np.asarray(y, float)})
    res = rg.ols(df, "y", ["x"], weights=None if w is None else np.asarray(w, float))
    rows = [("SQL formula", sql["slope"], sql["intercept"], sql["r2"]), ("numpy lstsq", beta[1], beta[0], np.nan),
            ("statsmodels", res.params["x"], res.params["const"], res.rsquared)]
    if dax is not None:
        rows.append(("Power BI (DAX)",) + tuple(dax))
    out = pd.DataFrame(rows, columns=["route", "slope", "intercept", "r2"]); out.insert(0, "fit", name)
    return out

g01 = io.dax_reference("G01").iloc[0]
g16 = io.dax_reference("G16"); mn_dax = g16[(g16["Census X[X Code]"] == "pctBachelorsormore") & (g16["Census Y[Y Code]"] == "pctNumHHPubAssist")].iloc[0]
g18 = io.dax_reference("G18").set_index("Census X[X Code]")
fits = pd.concat([
    routes("CP3 Minnesota: public assistance ~ education", mn.pctBachelorsormore, mn.pctNumHHPubAssist,
           dax=(mn_dax["Fit Slope"], mn_dax["Fit Intercept"], mn_dax["Fit R²"])),
    routes("CP5 BOOK $20: monthly units ~ average price", b.avg_price, b.units,
           dax=(g01["Book $20 Price Slope"], np.nan, g01["Book $20 Price R²"])),
    routes("CP7/8 fee groups, unweighted", f.monthly_fee, f.stop_rate, dax=(g01["OLS Fee Slope"], g01["OLS Fee Intercept"], g01["OLS Fee R²"])),
    routes("CP9 fee groups, weighted by subscribers", f.monthly_fee, f.stop_rate, w=f.subscribers,
           dax=(g01["WLS Fee Slope"], g01["WLS Fee Intercept"], g01["WLS Fee R²"])),
    *[routes(f"CP11 penetration ~ {c}", u[c], u.penetration,
             dax=(g18.loc[c, "Pen Fit Slope"], g18.loc[c, "Pen Fit Intercept"], g18.loc[c, "Pen Fit R²"]))
      for c in ["MedianHHInc", "pctBachelorsormore", "pctNumHHPubAssist"]],
])
def max_rel(g, col):
    v = g[col].dropna().to_numpy(float)
    return 0.0 if len(v) < 2 else float((v.max() - v.min()) / np.abs(v).max())
agree = fits.groupby("fit", sort=False).apply(lambda g: pd.Series({c: max_rel(g, c) for c in ["slope", "intercept", "r2"]}), include_groups=False)
fits
""")
nb.code("""
agree
""")
nb.md("### CP12 — two predictors by matrix algebra")
nb.code("""
two = rg.sql_two_predictors(u.MedianHHInc, u.pctBachelorsormore, u.penetration)
sm_two = rg.ols(u, "penetration", ["MedianHHInc", "pctBachelorsormore"])
X = np.column_stack([np.ones(len(u)), u.MedianHHInc, u.pctBachelorsormore]).astype(float)
ls = np.linalg.lstsq(X, u.penetration.to_numpy(float), rcond=None)[0]
cp12 = pd.DataFrame({"SQL matrix algebra": [two["b0"], two["b1"], two["b2"], two["r2"]],
                     "statsmodels": [*sm_two.params.values, sm_two.rsquared],
                     "numpy lstsq": [*ls, np.nan]}, index=["intercept", "MedianHHInc", "pctBachelorsormore", "R²"])
cp12["max_rel_diff"] = cp12.apply(lambda r: (r.max() - r.min()) / abs(r).max(), axis=1)
cp12
""")
nb.md("### X2 — Wilson intervals and NTILE deciles computed in both tools")
nb.code("""
g10 = io.dax_reference("G10").dropna(subset=["Cohort Subscribers"]).set_index("Fee Groups[Monthly Fee]")
lo, hi = rg.wilson(f.first_year_stops, f.subscribers)
w = pd.DataFrame({"fee": f.monthly_fee, "lo_py": lo, "hi_py": hi}).set_index("fee").join(g10[["Stop Rate Wilson Low", "Stop Rate Wilson High"]])
wilson_diff = float(np.nanmax(np.abs(np.r_[w.lo_py - w["Stop Rate Wilson Low"], w.hi_py - w["Stop Rate Wilson High"]])))
fit = rg.sql_ols(b.avg_price, b.units); e = fit["intercept"] + fit["slope"] * b.avg_price
dec = pd.DataFrame({"decile": rg.ntile_desc(e.to_numpy(), 10), "units": b.units, "exp": e}).groupby("decile").agg(months=("units", "size"), actual=("units", "mean"))
g23 = io.dax_reference("G23").set_index("Decile[Decile]")
dec = dec.join(g23[["Decile Months", "Decile Actual Units"]])
decile_ok = bool((dec["months"] == dec["Decile Months"]).all() and np.allclose(dec["actual"], dec["Decile Actual Units"], rtol=1e-12))
print(f"Wilson max abs difference: {wilson_diff:.2e};  deciles identical: {decile_ok}")
dec
""")
nb.code("""
worst = agree.max(axis=1)
fig, ax = plt.subplots(figsize=(8, 3.6))
y = np.arange(len(worst))
ax.barh(y, np.log10(np.maximum(worst.values, 1e-17)) + 17, left=-17, color=BLUE, height=0.55)
ax.axvline(-9, color=ALERT_RED, lw=1.5, ls="--")
ax.text(-9.1, len(worst) - 0.75, "tolerance 1e-9", ha="right", va="center", fontsize=9, color=INK)
ax.set_yticks(y, [s.replace(": ", ":\\n", 1) for s in worst.index], fontsize=8)
ax.set_xlim(-17, -7); ax.set_xlabel("log10 of largest relative difference between routes"); ax.set_ylabel("Regression")
ax.set_title("Every route gives the same line"); viz.subtitle(ax, "Largest relative difference across SQL formula, numpy, statsmodels and Power BI")
viz.save(fig, "route_agreement", "02")
""")
nb.md("## Conclusion")
nb.code("""
x1 = bool((agree.max(axis=1) <= 1e-9).all() and (cp12["max_rel_diff"].dropna() <= 1e-9).all())
x2 = bool(wilson_diff <= 1e-9 and decile_ok)
display(pd.DataFrame([("X1", "Supported" if x1 else "Rejected", f"worst relative difference {agree.values.max():.1e}; CP12 {cp12['max_rel_diff'].max():.1e}"),
                      ("X2", "Supported" if x2 else "Rejected", f"Wilson {wilson_diff:.1e}; deciles identical {decile_ok}")],
                     columns=["check", "verdict", "evidence"]))
assert x1 and x2
""")
nb.md("""
Every best-fit line used in the solution — the Minnesota census line, the BOOK $20 price line, the unweighted and
weighted fee lines, the three penetration lines and the two-predictor penetration model — is identical (to within
floating-point rounding, far below 1e-9) whether computed with the chapter's SQL formulas, numpy, statsmodels or the
Power BI measures. The Wilson intervals and NTILE deciles also agree exactly.

## Recommendations
* The DAX measures can be trusted as the production implementation; Python is the reference for anything DAX cannot
  express (diagnostics, inference, validation).
* Keep the literal CP12 implementation as a regression test: it is the listing most likely to be miscopied.

**Data caveats:** the BOOK $20 intercept is not exposed as a measure, so its DAX route checks slope and R² only.
""")

if __name__ == "__main__":
    print(nb.write())
