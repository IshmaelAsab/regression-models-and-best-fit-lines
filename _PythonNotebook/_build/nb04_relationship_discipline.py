from nb import SETUP, Notebook

nb = Notebook("04_relationship_discipline.ipynb")
nb.md("""
# 04 — Relationship discipline: is the line real?

## Introduction and hypotheses
A straight line can be drawn through any cloud of points. Reference patterns CP2 and CP3 fit one through Minnesota zip
codes — share of adults with a bachelor's degree against share of households on public assistance — and find a very
low R². This notebook turns that lesson into a repeatable test so that weak correlates are never used to target.

| ID | Hypothesis | Test | Decision rule (fixed in the plan) |
|---|---|---|---|
| H2 | In Minnesota zips, college education is linearly related to public assistance | OLS + LOWESS + Spearman | **Supported** if \\|r\\| ≥ 0.30 and R² ≥ 0.10; **Partly** if a non-linear monotone pattern with \\|ρ\\| ≥ 0.30; else **Rejected** |
""")
nb.md("""
## Review
CP2 exports the Minnesota pairs ordered by zip code and the chapter overlays a moving average. A moving average is only
meaningful when sorted by X; ordered by zip it averages geographic neighbours, not similar education levels. CP3 then
computes slope, intercept and R² from sufficient statistics (proved identical to statsmodels and DAX in notebook 02).
The catalogue adds LOWESS (T06), rank correlation and slope inference (T07), decile binning (T08) and robust and
spline fits (T09).
""")
nb.md("""
## Methodology
* Unit: zip code (ZCTA). Minnesota: 879 zips with both values; all states for generalisation.
* Strength: Pearson r, R², slope with 95% CI. Shape: LOWESS (frac 0.3), moving average sorted by X (window 50),
  decile medians, Spearman ρ, Huber robust slope and a cubic B-spline (4 df).
* Assumption gate: Breusch–Pagan test on the OLS residuals; if failed, report HC3 robust errors.
* Generalisation: the same line in every state with ≥ 30 zips, and all 78 pairs of the 13 census variables nationally.
""")
nb.code(SETUP + """
import statsmodels.api as sm, statsmodels.formula.api as smf
from scipy import stats
from statsmodels.stats.diagnostic import het_breuschpagan
z = io.load_layer("zip_model")
X, Y = "pctBachelorsormore", "pctNumHHPubAssist"
mn = z[z.Stab == "MN"].dropna(subset=[X, Y]).sort_values("zcta5").reset_index(drop=True)
print(f"Minnesota zips with both values: {len(mn)}")
""")
nb.md("## Analysis\n### Strength and shape of the Minnesota line")
nb.code("""
res = rg.ols(mn, Y, [X]); rob = rg.ols(mn, Y, [X], robust=True)
s = rg.slope_summary(res, X)
pear, spear = stats.pearsonr(mn[X], mn[Y]), stats.spearmanr(mn[X], mn[Y])
bp = het_breuschpagan(res.resid, res.model.exog)
huber = sm.RLM(mn[Y], sm.add_constant(mn[X]), M=sm.robust.norms.HuberT()).fit()
spline = smf.ols(f"{Y} ~ bs({X}, df=4)", mn).fit()
lx, ly = rg.lowess(mn[X], mn[Y], frac=0.3)
strength = pd.DataFrame([
    ("OLS slope (per 1.0 = 100 points of education)", s["estimate"], f"95% CI {s['ci_low']:.4f} to {s['ci_high']:.4f}"),
    ("OLS slope, HC3 robust p-value", rob.pvalues[X], "heteroscedasticity-robust"),
    ("R²", s["r2"], "straight line"),
    ("Pearson r", pear.statistic, f"p = {pear.pvalue:.3f}"),
    ("Spearman rho", spear.statistic, f"p = {spear.pvalue:.3f}"),
    ("Huber robust slope", huber.params[X], "down-weights outlying zips"),
    ("Cubic spline R² (4 df)", spline.rsquared, "allows bends"),
    ("Breusch-Pagan p-value", bp[1], "constant variance test"),
], columns=["statistic", "value", "note"])
strength
""")
nb.code("""
fig, ax = plt.subplots(figsize=(8, 5))
ax.scatter(mn[X], mn[Y], s=10, color=GREY, alpha=0.45, label="Minnesota zip", edgecolors="none")
xs = np.linspace(mn[X].min(), mn[X].max(), 50)
ax.plot(xs, res.params["const"] + res.params[X] * xs, color=VERMILLION, lw=2, label=f"Straight line (R² {s['r2']:.3f})")
ax.plot(lx, ly, color=BLUE, lw=2, label="LOWESS smoother")
ax.xaxis.set_major_formatter(viz.fmt_pct()); ax.yaxis.set_major_formatter(viz.fmt_pct())
ax.set_ylim(0, mn[Y].quantile(0.995)); ax.set_xlabel("Adults with a bachelor's degree or more")
ax.set_ylabel("Households on public assistance")
ax.set_title("No straight line links education and public assistance in Minnesota")
viz.subtitle(ax, f"{len(mn)} zip codes; reference patterns CP2-CP3")
ax.legend(loc="upper right", fontsize=9)
viz.save(fig, "mn_scatter_fit", "04")
""")
nb.md("### The CP2 moving-average trap: order by X, not by zip")
nb.code("""
ma_x, ma_y = rg.moving_average_by_x(mn[X], mn[Y], window=50)
k = np.ones(50) / 50
zip_x, zip_y = np.convolve(mn[X], k, "valid"), np.convolve(mn[Y], k, "valid")
fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
for ax, (xx, yy, t, sub) in zip(axes, [(zip_x, zip_y, "Ordered by zip code (as CP2)", "Averages neighbouring places"),
                                      (ma_x, ma_y, "Ordered by education (correct)", "Averages similar education levels")]):
    ax.plot(xx, yy, color=BLUE, lw=2)
    ax.set_title(t); viz.subtitle(ax, sub)
    ax.xaxis.set_major_formatter(viz.fmt_pct()); ax.yaxis.set_major_formatter(viz.fmt_pct(1))
    ax.set_xlabel("50-zip moving average of education")
axes[0].set_ylabel("50-zip moving average of public assistance"); axes[1].set_ylabel(" ")
viz.save(fig, "moving_average_order", "04")
""")
nb.md("### Decile binning: median public assistance by education decile")
nb.code("""
mn["edu_decile"] = pd.qcut(mn[X], 10, labels=range(1, 11))
dec = mn.groupby("edu_decile", observed=True).agg(zips=(Y, "size"), edu_median=(X, "median"), assist_median=(Y, "median"))
dec.round(4)
""")
nb.md("### Generalisation 1 — the same line in every state")
nb.code("""
rows = []
for st, g in z.dropna(subset=[X, Y]).groupby("Stab"):
    if len(g) >= 30:
        f = rg.sql_ols(g[X], g[Y]); rho = stats.spearmanr(g[X], g[Y]).statistic
        rows.append((st, len(g), f["slope"], f["r2"], np.sign(f["slope"]) * np.sqrt(f["r2"]), rho))
states = pd.DataFrame(rows, columns=["state", "zips", "slope", "r2", "r", "spearman"]).sort_values("r2", ascending=False)
fig, ax = plt.subplots(figsize=(11, 4))
cols = [VERMILLION if s == "MN" else BLUE for s in states.state]
ax.bar(states.state, states.r2, color=cols, width=0.7)
ax.axhline(0.10, color=GREY, ls="--", lw=1); ax.text(len(states) - 1, 0.105, "R² 0.10 threshold", ha="right", fontsize=9, color=INK)
mn_pos = list(states.state).index("MN"); ax.text(mn_pos, states.r2.iloc[mn_pos] + 0.01, "MN", ha="center", fontsize=9, color=INK)
ax.tick_params(axis="x", labelsize=7, rotation=90); ax.set_xlabel("State"); ax.set_ylabel("R² of the straight line")
ax.set_title(f"Only {(states.r2 >= 0.10).sum()} of {len(states)} states reach R² 0.10 for the same line")
viz.subtitle(ax, "Public assistance ~ education, fitted separately in each state with 30+ zips")
viz.save(fig, "state_r2", "04")
states.describe().round(3)
""")
nb.md("### Generalisation 2 — which census relationships are genuinely straight?")
nb.code("""
from bflib.prep import CENSUS_X
pairs = []
cz = z.dropna(subset=CENSUS_X)
for i, a in enumerate(CENSUS_X):
    for b in CENSUS_X[i + 1:]:
        r = stats.pearsonr(cz[a], cz[b]).statistic; rho = stats.spearmanr(cz[a], cz[b]).statistic
        pairs.append((a, b, r, r * r, rho))
pairs = pd.DataFrame(pairs, columns=["x", "y", "r", "r2", "spearman"]).sort_values("r2", ascending=False)
pairs["shape"] = np.where(pairs.r2 >= 0.30, "strong straight line",
                 np.where(pairs.spearman.abs() >= 0.30, "monotone but not straight", "weak"))
print(f"{len(cz):,} zips with all 13 variables; {len(pairs)} pairs")
display(pairs.groupby("shape").size().to_frame("pairs"))
pairs.head(10).round(3)
""")
nb.md("## Conclusion")
nb.code("""
supported = abs(pear.statistic) >= 0.30 and s["r2"] >= 0.10
partly = (not supported) and abs(spear.statistic) >= 0.30
report.record("H2", "P2 Relationship Discipline", "In Minnesota zips, college education is linearly related to public assistance",
              "Supported if |r| >= 0.30 and R² >= 0.10; Partly if monotone non-linear with |rho| >= 0.30; else Rejected",
              {"pearson_r": pear.statistic, "r2": s["r2"], "spearman_rho": spear.statistic, "slope": s["estimate"],
               "slope_ci_low": s["ci_low"], "slope_ci_high": s["ci_high"], "spline_r2": spline.rsquared,
               "states_r2_ge_0_10": int((states.r2 >= 0.10).sum()), "states": len(states)},
              rg.verdict(supported, partly), "Census ratios are survey estimates; small zips are noisy; associations, not causes.", "04")
""")
nb.code("""
states.to_parquet(DATA / "nb04_state_fits.parquet", index=False)
pairs.to_parquet(DATA / "nb04_census_pairs.parquet", index=False)
pd.DataFrame({"x": lx, "y": ly}).to_parquet(DATA / "nb04_mn_lowess.parquet", index=False)
pd.DataFrame({"x": ma_x, "y": ma_y}).to_parquet(DATA / "nb04_mn_ma_by_x.parquet", index=False)
dec.reset_index().astype({"edu_decile": int}).to_parquet(DATA / "nb04_mn_deciles.parquet", index=False)
""")
nb.md("""
**H2 — Rejected.** In Minnesota the straight line explains half a percent of the variation in public assistance
(R² 0.005, r = −0.07). The slope clears p < 0.05 only with naive errors (p = 0.03) and not with robust errors (HC3 p = 0.08); either way its
effect is negligible: a 10-point rise in degree holders goes with a 0.2-point fall in assistance. The rank correlation is
essentially zero (ρ = −0.02), decile medians are flat, LOWESS is flat, and a flexible spline does no better. There is no
hidden non-linear relationship either, so "Partly supported" does not apply. Nationally the pattern repeats: only a
minority of states reach R² 0.10 for the same line.

The national census pairs show what a real relationship looks like: income, per-capita income, home value and education
form a tightly related cluster with genuinely straight lines, while many other pairs are weak.

## Recommendations
1. **Do not target or segment on public assistance as a proxy for education** (or vice versa); the relationship is
   too weak to act on.
2. **Make R² and the rank correlation visible next to every fitted line** in the report, with the verdict text.
3. **Always sort by X before a moving average** — the CP2 ordering by zip code produces a meaningless curve.
4. Use the strongly related income/education/home-value cluster with care in models: the variables overlap (H4).

**Data caveats:** zip-level census shares are estimates with large error in small zips; correlation is not causation.
""")

if __name__ == "__main__":
    print(nb.write())
