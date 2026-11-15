from nb import SETUP, Notebook

nb = Notebook("08_model_quality.ipynb")
nb.md("""
# 08 — Model quality: how far can each line be trusted?

## Introduction and hypotheses
A low R² does not make a model useless, and a high R² does not make it reliable. Reference pattern CP6 scores months
with the BOOK $20 price line, bins them into expected-value deciles and compares actual with expected sales. This
notebook validates every model in the solution the same way: out of sample, with diagnostics, in one scorecard.

| ID | Hypothesis | Test | Decision rule (fixed in the plan) |
|---|---|---|---|
| H6 | Even with a low R², the price model ranks months usefully | Decile lift, out of time | **Supported** if top-decile actual ≥ 1.5 × bottom-decile actual **and** Spearman(prediction, actual) ≥ 0.30 on the holdout |
""")
nb.md("""
## Review
CP6 assigns NTILE(10) deciles by the fitted value (descending) and compares average actual and expected units — a
calibration and lift view (T19). The source SQL's GROUP BY is malformed; the intended `GROUP BY exp_decile` is used,
and the deciles were proved identical to the DAX measures in notebook 02. In-sample lift flatters a model; the plan
requires out-of-time validation (T20) and residual diagnostics (T21) for every OLS model.
""")
nb.md("""
## Methodology
* H6: rolling-origin forecasts — refit the CP5 line on all months before month *t* and predict month *t*, for every
  month after the first 36 (40 genuine out-of-sample predictions); Spearman correlation and NTILE(10) lift on those.
* Diagnostics (T21): Breusch–Pagan (constant variance), Jarque–Bera (normal residuals), Durbin–Watson (time series),
  Cook's distance (share of observations above 4/n).
* Scorecard: in-sample fit, out-of-sample fit and the assumption gate for every model used in notebooks 03–07.
""")
nb.code(SETUP + """
from scipy import stats
import statsmodels.api as sm
from statsmodels.stats.diagnostic import het_breuschpagan
from statsmodels.stats.stattools import jarque_bera, durbin_watson
b = io.load_layer("book20_monthly").sort_values("period").reset_index(drop=True)
""")
nb.md("## Analysis\n### CP6 — In-sample decile lift")
nb.code("""
fit = rg.sql_ols(b.avg_price, b.units)
b["expected"] = fit["intercept"] + fit["slope"] * b.avg_price
b["decile"] = rg.ntile_desc(b.expected.to_numpy(), 10)
ins = b.groupby("decile").agg(months=("units", "size"), avg_price=("avg_price", "mean"), actual=("units", "mean"), expected=("expected", "mean"))
lift_in = ins.actual.iloc[0] / ins.actual.iloc[-1]
print(f"in-sample: R² {fit['r2']:.3f}; top/bottom decile lift {lift_in:.1f}x; Spearman {stats.spearmanr(b.expected, b.units).statistic:.2f}")
ins.round(1)
""")
nb.md("### H6 — Out of time: rolling-origin predictions")
nb.code("""
rows = []
for t in range(36, len(b)):
    tr = b.iloc[:t]; f_ = rg.sql_ols(tr.avg_price, tr.units)
    rows.append(dict(period=b.period[t], actual=b.units[t], predicted=f_["intercept"] + f_["slope"] * b.avg_price[t], train_months=t))
ho = pd.DataFrame(rows)
ho["decile"] = rg.ntile_desc(ho.predicted.to_numpy(), 10)
out = ho.groupby("decile").agg(months=("actual", "size"), actual=("actual", "mean"), predicted=("predicted", "mean"))
rho = stats.spearmanr(ho.predicted, ho.actual)
lift_out = out.actual.iloc[0] / out.actual.iloc[-1]
mean_rmse = np.sqrt(((ho.actual - np.array([b.units[:t].mean() for t in ho.train_months])) ** 2).mean())
rmse = np.sqrt(((ho.actual - ho.predicted) ** 2).mean())
print(f"{len(ho)} out-of-sample months; Spearman {rho.statistic:.2f} (p = {rho.pvalue:.4f}); top/bottom decile lift {lift_out:.1f}x")
print(f"RMSE {rmse:.1f} units vs {mean_rmse:.1f} for a naive 'average so far' forecast")
out.round(1)
""")
nb.code("""
fig, axes = plt.subplots(1, 2, figsize=(11, 4), sharey=True)
for ax, tab, ecol, t, sub in [(axes[0], ins, "expected", "In sample (CP6)", f"{len(b)} months, lift {lift_in:.1f}x"),
                              (axes[1], out, "predicted", "Out of time (rolling origin)", f"{len(ho)} months, lift {lift_out:.1f}x, Spearman {rho.statistic:.2f}")]:
    x = np.arange(1, 11)
    ax.bar(x - 0.2, tab.actual, width=0.4, color=BLUE, label="Actual units")
    ax.bar(x + 0.2, tab[ecol], width=0.4, color=ORANGE, label="Expected units")
    ax.set_xticks(x); ax.set_xlabel("Decile of expected units (1 = highest)"); ax.set_title(t); viz.subtitle(ax, sub)
axes[0].set_ylabel("Average units per month"); axes[1].set_ylabel(" "); axes[0].legend(fontsize=9)
fig.suptitle("The weak price line still ranks months - in and out of sample", x=0.06, ha="left", fontsize=12, fontweight="bold", color=INK)
fig.tight_layout()
viz.save(fig, "decile_lift", "08")
""")
nb.md("### Residual diagnostics for every OLS model")
nb.code("""
z = io.load_layer("zip_model"); fg = io.load_layer("fee_groups")
mn = z[z.Stab == "MN"].dropna(subset=["pctBachelorsormore", "pctNumHHPubAssist"])
u = z[z.in_chapter_universe].dropna(subset=["MedianHHInc", "pctBachelorsormore"])
models = {
    "P2 Minnesota census line (CP3)": (rg.ols(mn, "pctNumHHPubAssist", ["pctBachelorsormore"]), False),
    "P3 penetration ~ income + education (CP12)": (rg.ols(u, "penetration", ["MedianHHInc", "pctBachelorsormore"]), False),
    "P4 BOOK $20 price line (CP5)": (rg.ols(b, "units", ["avg_price"]), True),
    "P5 fee groups, weighted (CP9)": (rg.ols(fg, "stop_rate", ["monthly_fee"], weights=fg.subscribers), False),
}
diag = []
for name, (m, ts) in models.items():
    w = sm.OLS(m.model.wendog, m.model.wexog).fit()   # whitened model (identical to m for OLS; weight-transformed for WLS)
    resid = w.resid
    bp = het_breuschpagan(resid, m.model.exog)[1]; jb = jarque_bera(resid)[1]   # original design keeps the constant
    cook = w.get_influence().cooks_distance[0]
    diag.append(dict(model=name, n=int(m.nobs), r2=m.rsquared, breusch_pagan_p=bp, jarque_bera_p=jb,
                     durbin_watson=durbin_watson(resid) if ts else np.nan, share_cooks_gt_4_over_n=float((cook > 4 / m.nobs).mean()),
                     max_cooks=float(cook.max())))
diag = pd.DataFrame(diag)
diag["assumption_gate"] = np.where((diag.breusch_pagan_p < 0.05) | (diag.jarque_bera_p < 0.05),
                                   "fails - robust/HAC errors or weighting used", "passes")
diag.round(4)
""")
nb.code("""
m = models["P4 BOOK $20 price line (CP5)"][0]
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
axes[0].scatter(m.fittedvalues, m.resid, color=BLUE, s=22, alpha=0.75)
axes[0].axhline(0, color=GREY, lw=1); axes[0].set_xlabel("Fitted units"); axes[0].set_ylabel("Residual units")
axes[0].set_title("Residuals vs fitted"); viz.subtitle(axes[0], f"Uneven spread: Breusch-Pagan p = {het_breuschpagan(m.resid, m.model.exog)[1]:.4f}")
(osm, osr), (slope, inter, _) = stats.probplot(m.resid, dist="norm")
axes[1].scatter(osm, osr, color=BLUE, s=22, alpha=0.75); axes[1].plot(osm, inter + slope * osm, color=GREY, lw=1)
axes[1].set_xlabel("Normal quantile"); axes[1].set_ylabel("Ordered residual"); axes[1].set_title("Normal Q-Q")
viz.subtitle(axes[1], "Right tail: a few months far above the line")
fig.suptitle("BOOK $20 price line: why HAC errors and a lift test are needed", x=0.06, ha="left", fontsize=12, fontweight="bold", color=INK)
fig.tight_layout()
viz.save(fig, "book20_diagnostics", "08")
""")
nb.md("### Scorecard: every model in the solution")
nb.code("""
pen = pd.read_parquet(DATA / "nb05_model_comparison.parquet").set_index("model")
pen_all = pd.read_parquet(DATA / "nb05_model_comparison_all_zip.parquet").set_index("model")
lq = pd.read_parquet(DATA / "nb07_logit_quality.parquet").iloc[0]
reg = report.register().set_index("id")
score = pd.DataFrame([
    ("H1", "Negative-binomial day-of-week model (2004 starts)", "deviance explained", 0.507, "n/a (descriptive, one year)", np.nan, "count model; dispersion estimated"),
    ("H2", "Minnesota census line (CP3)", "R²", diag.r2[0], "statewide replication: 8 of 50 states reach R² 0.10", np.nan, diag.assumption_gate[0]),
    ("H3", "Penetration ~ income + education (CP12)", "R²", diag.r2[1], "5-fold CV R²", pen.loc["OLS, income + education (CP12)", "cv_r2"], diag.assumption_gate[1]),
    ("H9", "Penetration WLS, 13 census variables", "R²", np.nan, "5-fold CV R²", pen.loc["WLS by households, 13 variables", "cv_r2"], "weighted by households"),
    ("H9", "Penetration Poisson + offset (target scoring)", "R²", np.nan, "5-fold CV R² (all-zip universe)", pen_all.loc["Poisson with household offset", "cv_r2"], "quasi-Poisson errors"),
    ("H5", "BOOK $20 price line (CP5)", "R²", diag.r2[2], "rolling-origin Spearman", rho.statistic, diag.assumption_gate[2]),
    ("H7", "Fee groups, weighted (CP9)", "R²", diag.r2[3], "bootstrap: slope sign stable", 1.0, diag.assumption_gate[3]),
    ("H8", "Subscriber logistic model (fee + controls)", "AUC", np.nan, "2005 holdout AUC", lq.auc, "calibration actual/predicted " + f"{lq.calibration:.3f}"),
], columns=["hypothesis", "model", "in_sample_metric", "in_sample", "out_of_sample_test", "out_of_sample", "assumptions"])
score["verdict"] = score.hypothesis.map(reg.verdict)
score.round(3)
""")
nb.md("## Conclusion")
nb.code("""
h6 = lift_out >= 1.5 and rho.statistic >= 0.30
report.record("H6", "P6 Model Quality", "Even with a low R², the price model ranks months usefully",
              "Supported if out-of-time top-decile actual >= 1.5x bottom-decile actual and Spearman >= 0.30",
              {"holdout_months": len(ho), "holdout_spearman": rho.statistic, "holdout_lift": lift_out, "in_sample_lift": lift_in,
               "in_sample_r2": fit["r2"], "rmse": rmse, "rmse_naive_mean": mean_rmse}, rg.verdict(h6),
              "40 holdout months (4 per decile); later months have lower prices and volumes, so ranking partly reflects the time trend.", "08")
""")
nb.code("""
ins.reset_index().assign(sample="in sample").to_parquet(DATA / "nb08_lift_in_sample.parquet", index=False)
out.reset_index().assign(sample="out of time").to_parquet(DATA / "nb08_lift_out_of_time.parquet", index=False)
ho.to_parquet(DATA / "nb08_rolling_predictions.parquet", index=False)
diag.to_parquet(DATA / "nb08_diagnostics.parquet", index=False)
score.to_parquet(DATA / "nb08_scorecard.parquet", index=False)
""")
nb.md("""
**H6 — Supported, with a caveat.** Although the BOOK $20 line explains only 11% of monthly variation, it ranks months
well: on 40 genuinely out-of-sample months the Spearman correlation between prediction and actual is about 0.6 and the
top decile sells many times the bottom decile. A low R² measures how far individual months sit from the line, not
whether the line orders them correctly. Two limits keep it honest: out of sample the predicted *levels* run well above actual
(the top decile predicts about 82 units a month and sells about 33), and its error (RMSE about 60 units) is only
slightly better than a naive "average so far" forecast (about 64). Part of the ranking power also comes from the time
trend. The line is a ranking aid, not a demand forecast.

The diagnostics show why the solution never relies on plain OLS errors: the price line has non-constant variance and a
heavy right tail, the census and penetration lines fail normality with very large n, and the fee model is a weighted
fit of grouped data. Each analysis therefore uses the appropriate remedy — HAC or robust errors, weighting, count
models, bootstrap and out-of-sample checks — as recorded in the scorecard.

## Recommendations
1. **Show R², an out-of-sample measure and the verdict together** on the Model Quality page; never R² alone.
2. **Use the price line to rank months for planning**, not to forecast exact volumes.
3. **Re-run notebook 08 after each data refresh**: if the holdout Spearman drops below 0.30, withdraw the ranking use.

**Data caveats:** 40 holdout months give 4 months per decile, so the decile values are noisy; the price data have a
trend that partly drives the ranking.
""")

if __name__ == "__main__":
    print(nb.write())
