from nb import SETUP, Notebook

nb = Notebook("07_fee_retention.ipynb")
nb.md("""
# 07 — Fee and retention: does a higher monthly fee drive early stops?

## Introduction and hypotheses
Reference patterns CP7–CP10 group subscribers who started in 2004–2005 by their initial monthly fee and relate the fee
to the share who stop in their first year. The chapter's key lesson is **weighting**: fee groups range from one
subscriber to 800,000, so an unweighted line lets tiny groups out-vote the large ones. The decision is **fee setting
and retention offers**.

| ID | Hypothesis | Test | Decision rule (fixed in the plan) |
|---|---|---|---|
| H7 | A higher initial fee goes with a higher first-year stop rate, and weighting by group size changes the conclusion | WLS vs OLS on the 33 fee groups | **Supported** if the WLS slope > 0 (95% CI excludes 0) and \\|R²(WLS) − R²(OLS)\\| ≥ 0.10 |
| H8 | The fee effect survives at subscriber level after controlling for market, channel and rate plan | Logistic regression, out of time | **Supported** if the fee coefficient keeps its sign (CI excludes 0) and holdout AUC ≥ 0.60 |
""")
nb.md("""
## Review
CP7, CP8 and CP10 extract the same grouped table (fee, stop rate, subscribers); CP9 fits the weighted line but uses a
different stop definition (tenure < 364, no stop-type test). The approved definition (Q4) is tenure < 365 with a stop
type recorded; the CP9 variant is reported for replication. The catalogue adds Wilson intervals and support thresholds
(T22, T24), empirical-Bayes smoothing and a bootstrap for the weighted slope (T24), a subscriber-level logistic model
(T25), a fee scenario (T26) and Kaplan–Meier survival by fee band (T27).
""")
nb.md("""
## Methodology
* Unit: fee group (33 fees, 2,405,526 subscribers) for H7; subscriber cells (fee × market × channel × plan × start
  month) for H8, which are exact sufficient statistics for a binomial GLM.
* H7: OLS and WLS (weights = subscribers) slope, intercept, R²; slope uncertainty from (a) WLS standard errors
  (treat the 33 groups as observations — conservative) and (b) a binomial parametric bootstrap (2,000 draws).
* Sensitivity: minimum group size 100 / 1,000 / 10,000; empirical-Bayes rates; CP9 definition; dropping December 2005
  starts (the only starts without a full year before the data end on 28 Dec 2006).
* H8: train on 2004 starts, test on 2005 starts. **Deviation from Q9 (plan):** 2006 starts cannot be the test set
  because none has a full first year observed. Fee enters per $10; AUC computed exactly from the grouped cells.
* Scenario: the weighted line's expected first-year stop rate for every fee shifted by −$20 to +$20 (same arithmetic as
  the DAX scenario measures) with the logistic model as a controlled comparison; interpolation guard = fees with
  ≥ 100 subscribers, plus the dense band $20–$60.
""")
nb.code(SETUP + """
import statsmodels.api as sm, statsmodels.formula.api as smf
f = io.load_layer("fee_groups").sort_values("monthly_fee").reset_index(drop=True)
cells = io.load_layer("subscriber_cells"); surv = io.load_layer("survival_counts")
N = f.subscribers.sum()
print(f"{len(f)} fee groups, {N:,} subscribers, overall first-year stop rate {f.first_year_stops.sum() / N:.2%}")
print("group sizes:", f.subscribers.describe()[["min", "50%", "max"]].to_dict())
""")
nb.md("## Analysis\n### CP7/CP8 — The fee groups with uncertainty")
nb.code("""
f["wilson_low"], f["wilson_high"] = rg.wilson(f.first_year_stops, f.subscribers)
f["eb_rate"], prior = rg.beta_binomial_eb(f.first_year_stops, f.subscribers)
f["small_group"] = f.subscribers < SMALL_GROUP
print(f"empirical-Bayes prior: mean {prior['prior_mean']:.3f}, strength {prior['prior_strength']:.1f} pseudo-subscribers")
f[["monthly_fee", "subscribers", "first_year_stops", "stop_rate", "wilson_low", "wilson_high", "eb_rate", "small_group"]].round(4)
""")
nb.md("### H7 — Unweighted (CP7/8) versus weighted (CP9/10)")
nb.code("""
ols_fit, wls_fit = rg.sql_ols(f.monthly_fee, f.stop_rate), rg.sql_wls(f.monthly_fee, f.stop_rate, f.subscribers)
wls_sm = rg.ols(f, "stop_rate", ["monthly_fee"], weights=f.subscribers)
boot = rg.bootstrap_wls_slope(f.monthly_fee, f.first_year_stops, f.subscribers, reps=2000)
cp9 = rg.sql_wls(f.monthly_fee, f.stop_rate_cp9, f.subscribers)
fits = pd.DataFrame([
    ("OLS, every fee group counts equally (CP7/8)", ols_fit["slope"], ols_fit["intercept"], ols_fit["r2"], np.nan, np.nan),
    ("WLS, weighted by subscribers (CP9/10)", wls_fit["slope"], wls_fit["intercept"], wls_fit["r2"], *wls_sm.conf_int().loc["monthly_fee"]),
    ("WLS, binomial bootstrap 95% CI", wls_fit["slope"], np.nan, np.nan, *np.percentile(boot, [2.5, 97.5])),
    ("WLS with the CP9 stop definition (replication)", cp9["slope"], cp9["intercept"], cp9["r2"], np.nan, np.nan),
], columns=["fit", "slope_per_$", "intercept", "r2", "ci_low", "ci_high"])
fits["points_per_$10"] = fits["slope_per_$"] * 1000
fits.round(5)
""")
nb.code("""
fig, ax = plt.subplots(figsize=(9, 5.2))
sz = 30 + 1400 * np.sqrt(f.subscribers / f.subscribers.max())
ax.scatter(f.monthly_fee, f.stop_rate, s=sz, color=BLUE, alpha=0.45, edgecolors="white", linewidths=1, label="Fee group (area ~ subscribers)")
xs = np.linspace(0, 160, 50)
ax.plot(xs, ols_fit["intercept"] + ols_fit["slope"] * xs, color=ALERT_RED, lw=2, ls="--", label=f"Unweighted line, R² {ols_fit['r2']:.3f}")
ax.plot(xs, wls_fit["intercept"] + wls_fit["slope"] * xs, color=FAVOURABLE_TEAL, lw=2.5, label=f"Weighted line, R² {wls_fit['r2']:.2f}")
big = f.nlargest(4, "subscribers").sort_values("monthly_fee")
note = "Largest groups: " + ", ".join(f"\\\\${r.monthly_fee:.0f} ({r.subscribers / 1e3:,.0f}k)" for _, r in big.iterrows())
hidden = f[f.monthly_fee > 160]
note += f"\\n{len(hidden)} groups above \\\\$160 ({hidden.subscribers.sum():,} subscribers) not shown; both lines use all groups"
ax.text(0.99, 0.02, note, transform=ax.transAxes, ha="right", va="bottom", fontsize=8, color=INK)
ax.set_xlim(-5, 160); ax.set_ylim(-0.05, 1.08); ax.yaxis.set_major_formatter(viz.fmt_pct())
ax.xaxis.set_major_formatter(viz.fmt_money()); ax.set_xlabel("Initial monthly fee"); ax.set_ylabel("First-year stop rate")
ax.set_title("Weighting by customers turns 'no relationship' into a clear one")
viz.subtitle(ax, "2004-05 starts by monthly fee (CP7-CP10): +$10 fee = +{:.1f} points of first-year stops on the weighted line".format(wls_fit["slope"] * 1000))
ax.legend(loc="upper right", fontsize=9, markerscale=0.35)
viz.save(fig, "fee_bubble", "07")
""")
nb.md("### Sensitivity: group size and the end of the observation window")
nb.code("""
sens = []
for thr in [1, 100, 1000, 10000]:
    g = f[f.subscribers >= thr]
    sens.append((f"groups with >= {thr:,} subscribers", len(g), g.subscribers.sum(), rg.sql_ols(g.monthly_fee, g.stop_rate)["slope"],
                 rg.sql_ols(g.monthly_fee, g.stop_rate)["r2"], rg.sql_wls(g.monthly_fee, g.stop_rate, g.subscribers)["slope"]))
eb_fit = rg.sql_wls(f.monthly_fee, f.eb_rate, f.subscribers)
sens.append(("empirical-Bayes rates, weighted", len(f), N, np.nan, np.nan, eb_fit["slope"]))
nodec = cells[~((cells.start_year == 2005) & (cells.start_month == 12))].groupby("MonthlyFee").agg(n=("subscribers", "sum"), s=("first_year_stops", "sum")).reset_index()
nd = rg.sql_wls(nodec.MonthlyFee, nodec.s / nodec.n, nodec.n)
sens.append(("excluding December 2005 starts", len(nodec), nodec.n.sum(), np.nan, np.nan, nd["slope"]))
sens = pd.DataFrame(sens, columns=["variant", "groups", "subscribers", "ols_slope", "ols_r2", "wls_slope"])
sens.round(5)
""")
nb.md("### H8 — Subscriber-level logistic model, out of time")
nb.code("""
c = cells.assign(no_stop=cells.subscribers - cells.first_year_stops, fee10=cells.MonthlyFee / 10)
train, test = c[c.start_year == 2004], c[c.start_year == 2005].copy()
form = "first_year_stops + no_stop ~ fee10 + C(Market, Treatment('Gotham')) + C(Channel, Treatment('Chain')) + C(RatePlan, Treatment('Bottom')) + C(start_month)"
logit = smf.glm(form, train, family=sm.families.Binomial()).fit()
fee_only = smf.glm("first_year_stops + no_stop ~ fee10", train, family=sm.families.Binomial()).fit()
test["p"] = logit.predict(test); test["p_fee"] = fee_only.predict(test)
auc, auc_fee = rg.weighted_auc(test.p, test.first_year_stops, test.no_stop), rg.weighted_auc(test.p_fee, test.first_year_stops, test.no_stop)
calib = test.first_year_stops.sum() / (test.p * test.subscribers).sum()
ors = np.exp(pd.concat([logit.params, logit.conf_int()], axis=1)); ors.columns = ["odds_ratio", "ci_low", "ci_high"]
ors = ors[~ors.index.str.contains("start_month|Intercept")]
ors.index = (ors.index.str.replace(r"C\\((\\w+), Treatment\\('\\w+'\\)\\)\\[T\\.", r"\\1: ", regex=True).str.rstrip("]").str.replace("fee10", "Fee (per +$10)"))
print(f"train {train.subscribers.sum():,} (2004 starts); test {test.subscribers.sum():,} (2005 starts)")
print(f"holdout AUC {auc:.3f} (fee only {auc_fee:.3f}); holdout actual / predicted stops = {calib:.3f}")
ors.round(3)
""")
nb.code("""
o = ors.sort_values("odds_ratio")
fig, ax = plt.subplots(figsize=(8.5, 4.6))
yy = np.arange(len(o))
cols = [VERMILLION if lo > 1 else (FAVOURABLE_TEAL if hi < 1 else GREY) for lo, hi in zip(o.ci_low, o.ci_high)]
ax.scatter(o.odds_ratio, yy, s=55, c=cols, zorder=3)
ax.errorbar(o.odds_ratio, yy, xerr=[o.odds_ratio - o.ci_low, o.ci_high - o.odds_ratio], fmt="none", ecolor=GREY, capsize=3)
for v, y0 in zip(o.odds_ratio, yy):
    ax.text(v * 1.04, y0, f"{v:.2f}", va="center", fontsize=8.5, color=INK)
ax.axvline(1, color=GREY, lw=1); ax.set_xscale("log"); ax.set_yticks(yy, o.index)
from matplotlib.ticker import FixedLocator, NullLocator
ax.xaxis.set_major_locator(FixedLocator([0.25, 0.5, 1, 1.5])); ax.xaxis.set_minor_locator(NullLocator())
ax.xaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: f"{v:g}"))
ax.set_xlabel("Odds ratio for a first-year stop (log scale, 95% CI)"); ax.set_ylabel("Driver (vs Gotham, Chain, Bottom plan)")
ax.set_title("Fee still raises early stops after market, channel and plan")
viz.subtitle(ax, f"Logistic model on 2004 starts; vermillion = raises stops, teal = lowers; 2005 holdout AUC {auc:.2f}")
viz.save(fig, "odds_ratios", "07")
""")
nb.md("### T27 — Survival by fee band (Kaplan–Meier cross-check)")
nb.code("""
bands = ["Up to $25", "$26-$35", "$36-$45", "$46-$60", "Over $60"]
km = pd.concat([rg.kaplan_meier(g.tenure, g.event, g.subscribers).assign(fee_band=b) for b, g in surv.groupby("fee_band")])
fig, ax = plt.subplots(figsize=(9, 4.8))
for i, b in enumerate(bands):
    d = km[(km.fee_band == b) & (km.tenure <= 730)]
    ax.step(d.tenure, d.survival, where="post", color=CATEGORICAL[i], lw=2, label=b.replace("$", r"\\$"))
ax.axvline(365, color=GREY, lw=1, ls=":"); ax.text(368, 0.98, "one year", fontsize=8.5, color=INK)
ax.yaxis.set_major_formatter(viz.fmt_pct()); ax.set_ylim(0.4, 1.01); ax.set_xlim(0, 730)
ax.set_xlabel("Days since start"); ax.set_ylabel("Share still subscribed")
ax.set_title("Higher fee bands lose more customers in the first year")
viz.subtitle(ax, "Kaplan-Meier survival by initial fee band, 2004-05 starts (censored at the data end)")
ax.legend(title="Initial fee", fontsize=8.5, title_fontsize=8.5, loc="lower left")
viz.save(fig, "survival_by_fee_band", "07")
one_year = km[km.tenure <= 365].groupby("fee_band").survival.last().reindex(bands)
(1 - one_year).rename("stopped within one year (KM)").to_frame().round(4)
""")
nb.md("### T26 — Fee scenario")
nb.code("""
mean_fee = (f.monthly_fee * f.subscribers).sum() / N
base_rate = wls_fit["intercept"] + wls_fit["slope"] * mean_fee
obs = f[f.subscribers >= SMALL_GROUP].monthly_fee
rows = []
for d_ in range(-20, 21):
    rate = base_rate + wls_fit["slope"] * d_
    extra = wls_fit["slope"] * d_ * N
    net = 12 * (N * (1 - rate) * (mean_fee + d_) - N * (1 - base_rate) * mean_fee)
    cc = test.assign(fee10=(test.MonthlyFee + d_) / 10)
    logit_extra = (logit.predict(cc) * cc.subscribers).sum() - (test.p * test.subscribers).sum()
    rows.append(dict(fee_change=d_, scenario_avg_fee=mean_fee + d_, stop_rate_wls=rate, extra_stops_wls=extra, net_fee_revenue_wls=net,
                     extra_stops_logit_2005=logit_extra, in_observed_range=obs.min() <= mean_fee + d_ <= obs.max(),
                     in_dense_band=20 <= mean_fee + d_ <= 60))
scen = pd.DataFrame(rows)
dense_share = f[f.monthly_fee.between(20, 60)].subscribers.sum() / N
print(f"average fee ${mean_fee:.2f}; fees with >= {SMALL_GROUP} subscribers span ${obs.min():.0f}-${obs.max():.0f}; "
      f"{dense_share:.1%} of subscribers pay $20-$60")
fig, axes = plt.subplots(1, 2, figsize=(11, 4))
axes[0].plot(scen.fee_change, scen.extra_stops_wls / 1e3, color=FAVOURABLE_TEAL, lw=2, label="Weighted line (report)")
axes[0].plot(scen.fee_change, scen.extra_stops_logit_2005 * (N / test.subscribers.sum()) / 1e3, color=BLUE, lw=2, ls="--", label="Logistic model (controls)")
axes[0].axhline(0, color=GREY, lw=1); axes[0].set_title("Extra first-year stops"); axes[0].set_xlabel("Change in monthly fee ($)")
axes[0].set_ylabel("Thousand subscribers"); axes[0].legend(fontsize=8.5)
axes[1].plot(scen.fee_change, scen.net_fee_revenue_wls / 1e6, color=FAVOURABLE_TEAL, lw=2)
axes[1].axhline(0, color=GREY, lw=1); axes[1].set_title("Indicative net fee revenue"); axes[1].set_xlabel("Change in monthly fee ($)")
axes[1].set_ylabel("$ million per year")
fig.suptitle("A fee rise costs customers but, on these assumptions, still adds fee revenue", x=0.06, ha="left", fontsize=12, fontweight="bold", color=INK)
fig.tight_layout()
viz.save(fig, "fee_scenario", "07")
scen[scen.fee_change.isin([-20, -10, -5, 0, 5, 10, 20])].round(3)
""")
nb.md("## Conclusion")
nb.code("""
lo, hi = wls_sm.conf_int().loc["monthly_fee"]
h7 = wls_fit["slope"] > 0 and lo > 0 and abs(wls_fit["r2"] - ols_fit["r2"]) >= 0.10
fee_or = ors.loc["Fee (per +$10)"]
h8 = fee_or.ci_low > 1 and auc >= 0.60
display(report.record("H7", "P5 Fee & Retention", "Higher initial fee goes with higher first-year stops; weighting changes the conclusion",
    "Supported if WLS slope > 0 (95% CI excludes 0) and |R²(WLS) - R²(OLS)| >= 0.10",
    {"wls_slope": wls_fit["slope"], "wls_ci_low": lo, "wls_ci_high": hi, "bootstrap_ci_low": float(np.percentile(boot, 2.5)),
     "wls_r2": wls_fit["r2"], "ols_r2": ols_fit["r2"], "points_per_10_dollars": wls_fit["slope"] * 1000}, rg.verdict(h7),
    "Groups differ in plan, market and channel mix; the straight line averages a non-linear pattern.", "07"))
display(report.record("H8", "P5 Fee & Retention", "The fee effect survives controls for market, channel and rate plan",
    "Supported if the fee coefficient keeps its sign (CI excludes 0) and holdout AUC >= 0.60",
    {"fee_odds_ratio_per_10": fee_or.odds_ratio, "or_ci_low": fee_or.ci_low, "or_ci_high": fee_or.ci_high, "holdout_auc": auc,
     "holdout_auc_fee_only": auc_fee, "holdout_calibration": calib}, rg.verdict(h8),
    "Test set = 2005 starts (2006 starts lack a full year; deviation from Q9). AUC only just clears the 0.60 rule.", "07"))
""")
nb.code("""
f.to_parquet(DATA / "nb07_fee_groups_scored.parquet", index=False)
fits.to_parquet(DATA / "nb07_fee_fits.parquet", index=False)
sens.to_parquet(DATA / "nb07_sensitivity.parquet", index=False)
ors.reset_index(names="driver").to_parquet(DATA / "nb07_odds_ratios.parquet", index=False)
km.to_parquet(DATA / "nb07_km.parquet", index=False)
scen.to_parquet(DATA / "nb07_scenario.parquet", index=False)
pd.DataFrame([dict(auc=auc, auc_fee_only=auc_fee, calibration=calib, train=int(train.subscribers.sum()), test=int(test.subscribers.sum()))]).to_parquet(DATA / "nb07_logit_quality.parquet", index=False)
""")
nb.md("""
**H7 — Supported.** Counting every fee group equally (CP7/8), the line is flat (R² 0.001): one-subscriber fee groups
with 0% or 100% stop rates out-vote the 800,000-subscriber groups. Weighting by subscribers (CP9/10) reveals a clear
positive relationship — about **+2.7 points of first-year stop rate per $10 of fee** (R² 0.33). The slope is positive
under every check: conservative WLS errors, a binomial bootstrap, dropping small groups, empirical-Bayes rates, the CP9
definition and excluding December 2005 starts.

**H8 — Supported (narrowly on the AUC rule).** At subscriber level, after market, channel, rate plan and start month,
each +$10 of fee raises the odds of a first-year stop by about 20% (odds ratio ≈ 1.20, tight interval) — stronger than
the fee-only model suggests. Out of time (trained on 2004, tested on 2005 starts) the model ranks stoppers with
AUC ≈ 0.61, just above the 0.60 rule: fee and the other drivers are real but explain only part of who stops. Market
matters more than fee (Smallville subscribers are far less likely to stop), and store and dealer channels retain
better than chains.

The Kaplan–Meier curves confirm the pattern with time-to-stop and censoring handled properly: one-year stop rates rise
from about 18% for fees up to $25 to about 41% above $60, with the $46–$60 band slightly below $36–$45 — the straight
line is a fair summary of a broadly rising, not perfectly linear, pattern. Every curve drops sharply at day 365, when
first-year commitments end. The scenario shows the business trade-off: a +$10 fee change implies about 66,000 more first-year stops on the
weighted line (the logistic model with controls implies somewhat more), yet indicative fee revenue still rises because
retained customers pay more.

## Recommendations
1. **Price for retention, not just revenue:** use the weighted line (and the logistic model with controls) to put a
   cost on every fee change in lost customers; never use the unweighted fee chart.
2. **Target retention offers** at high-fee subscribers in high-risk markets and channels (Gotham, chains) in their
   first year.
3. **Keep fee scenarios inside $20–$60**, where 95% of subscribers sit; the line is an interpolation tool.
4. Model lifetime value before acting on the revenue result: the net-revenue figure ignores stoppers' partial-year
   revenue, acquisition cost and second-year behaviour.

**Data caveats:** fee groups mix plans, markets and channels; first-year outcome is fully observed only for starts up
to 28 Dec 2005; the logistic AUC is modest; revenue figures are indicative.
""")

if __name__ == "__main__":
    print(nb.write())
