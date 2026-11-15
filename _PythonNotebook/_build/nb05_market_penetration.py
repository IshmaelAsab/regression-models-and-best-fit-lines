from nb import SETUP, Notebook

nb = Notebook("05_market_penetration.ipynb")
nb.md("""
# 05 — Market penetration and potential: where are we under-represented?

## Introduction and hypotheses
Penetration = orders ÷ households for a zip code. Reference patterns CP11 and CP12 relate it to median household
income, education and public assistance. The business decision is **where to expand and whom to target**: zips that
order far less than their profile predicts are the addressable gap.

| ID | Hypothesis | Test | Decision rule (fixed in the plan) |
|---|---|---|---|
| H3 | Zip penetration rises with median household income and college education | Multiple OLS, standardised β, 5-fold CV | **Supported** if both β > 0 (95% CI excludes 0), R² ≥ 0.20, and CV R² within 0.05 of in-sample |
| H4 | Income and education overlap, so the second predictor adds little | VIF and incremental R² | **Supported** if VIF ≥ 2 and ΔR² from the second predictor < 0.05 |
| H9 | Under-penetrated zips cluster geographically, so there are addressable target markets | Moran's I on model residuals; concentration of potential | **Supported** if I > 0 with p < 0.01 and the top-decile potential zips hold ≥ 20% of potential orders |
""")
nb.md("""
## Review
CP11 builds the modelling table (zips with ≥ 1,000 households and ≥ 1 order); CP12 fits two predictors by matrix
algebra (proved in notebook 02). The chapter warns that unstandardised coefficients hide importance (income is in
dollars, education is a share) — hence standardised β (T13) — and that more predictors call for statistical tooling:
VIF, cross-validation and regularised or weighted models (T14). Notebook 07 shows that weighting by group size changes
conclusions; Phase 1 found the same risk here (the unweighted line over-predicts total orders), so a household-weighted
model is tested. The target list (T15) needs a model that also scores zero-order zips (approved Q8).
""")
nb.md("""
## Methodology
* Unit: zip code. Chapter universe 10,175 zips; all-zip universe adds zips with ≥ 1,000 households and no orders.
* H3/H4: OLS of penetration on income and education (CP12); standardised β with 95% CIs; VIF; incremental R² over
  the best single predictor; 5-fold CV R² (seed 20261114).
* Model choice for the target list: five candidates compared on out-of-fold R² **on the penetration scale** and on
  whether predicted orders reconcile to actual orders.
* Scoring the all-zip universe (with zero-order zips) is re-tested: a linear model goes negative there, so the
  Poisson model with a log-households offset (quasi-Poisson errors) is compared and used if it reconciles orders.
* Expected orders = predicted penetration × households; residual = actual − expected;
  potential = max(0, expected − actual). Tiers by potential: top 10% "High", next 20% "Medium", other positive "Low".
* H9: Moran's I of the penetration residuals with row-standardised 8-nearest-neighbour weights (great-circle distance),
  999 permutations.
""")
nb.code(SETUP + """
import statsmodels.api as sm
from bflib.prep import CENSUS_X
z = io.load_layer("zip_model")
u = z[z.in_chapter_universe].dropna(subset=["MedianHHInc", "pctBachelorsormore", "pctNumHHPubAssist"]).reset_index(drop=True)
print(f"chapter universe: {len(u):,} zips, {u.orders_all_time.sum():,} orders, {u.households.sum():,.0f} households")
print("penetration quantiles:", u.penetration.quantile([.1, .5, .9, .99]).round(5).to_dict())
""")
nb.md("## Analysis\n### One predictor at a time (CP11)")
nb.code("""
single = pd.DataFrame([dict(predictor=c, **{k: v for k, v in rg.slope_summary(rg.ols(u, "penetration", [c]), c).items()
                                            if k in ("estimate", "ci_low", "ci_high", "r2")})
                       for c in ["MedianHHInc", "pctBachelorsormore", "pctNumHHPubAssist"]])
single
""")
nb.code("""
fig, ax = plt.subplots(figsize=(8, 4.8))
ax.scatter(u.pctBachelorsormore, u.penetration * 1000, s=6, alpha=0.25, color=GREY, edgecolors="none", label="Zip code")
f = rg.ols(u, "penetration", ["pctBachelorsormore"]); xs = np.linspace(0, u.pctBachelorsormore.max(), 50)
ax.plot(xs, (f.params["const"] + f.params["pctBachelorsormore"] * xs) * 1000, color=VERMILLION, lw=2, label=f"Best-fit line (R² {f.rsquared:.2f})")
lx, ly = rg.lowess(u.pctBachelorsormore, u.penetration * 1000, frac=0.2); ax.plot(lx, ly, color=BLUE, lw=2, label="LOWESS smoother")
ax.set_ylim(0, np.percentile(u.penetration * 1000, 99)); ax.xaxis.set_major_formatter(viz.fmt_pct())
ax.set_xlabel("Adults with a bachelor's degree or more"); ax.set_ylabel("Orders per 1,000 households")
ax.set_title("Penetration rises with education - and bends upward")
viz.subtitle(ax, f"{len(u):,} zips with 1,000+ households and at least one order (CP11); top 1% of zips not shown")
ax.legend(loc="upper left", fontsize=9)
viz.save(fig, "penetration_vs_education", "05")
""")
nb.md("### H3 / H4 — Two predictors, standardised (CP12)")
nb.code("""
two = ["MedianHHInc", "pctBachelorsormore"]
m2 = rg.ols(u, "penetration", two)
betas = rg.standardized_coefficients(u, "penetration", two)
vif2 = rg.vif(u, two)
cv2 = rg.kfold_r2(u, "penetration", two)
delta = m2.rsquared - single.r2.max()
print(f"R² {m2.rsquared:.3f}; 5-fold CV R² {cv2:.3f}; best single R² {single.r2.max():.3f}; added by second predictor {delta:.3f}")
display(vif2.to_frame())
betas
""")
nb.code("""
three = ["MedianHHInc", "pctBachelorsormore", "pctNumHHPubAssist"]
b3 = rg.standardized_coefficients(u, "penetration", three)
fig, ax = plt.subplots(figsize=(8, 3.6))
lab = {"MedianHHInc": "Median household income", "pctBachelorsormore": "% bachelor's or more", "pctNumHHPubAssist": "% on public assistance"}
yy = np.arange(len(b3))[::-1]
ax.errorbar(b3.beta, yy, xerr=[b3.beta - b3.ci_low, b3.ci_high - b3.beta], fmt="o", color=BLUE, ms=8, capsize=4, lw=2)
for v, y0 in zip(b3.beta, yy):
    ax.text(v, y0 + 0.22, f"{v:+.2f}", ha="center", fontsize=9, color=INK)
ax.axvline(0, color=GREY, lw=1); ax.set_yticks(yy, [lab[p] for p in b3.predictor]); ax.set_ylim(-0.6, len(b3) - 0.3)
ax.set_xlabel("Standardised coefficient (SD change in penetration per SD of predictor)"); ax.set_ylabel("Predictor")
ax.set_title("Education matters most once units are comparable")
viz.subtitle(ax, "Standardised coefficients with 95% confidence intervals, three-predictor model")
viz.save(fig, "standardised_betas", "05")
b3
""")
nb.md("### Choosing the model for expected orders")
nb.code("""
X13 = list(CENSUS_X)
def design(df, xs):
    d = df[xs].astype(float).copy()
    for c, s in [("MedianHHInc", 1e4), ("MedianHValue", 1e5), ("PCI", 1e4)]:
        if c in d: d[c] /= s
    return sm.add_constant(d, has_constant="add")

uw = z[z.in_chapter_universe].dropna(subset=X13).reset_index(drop=True)
rng = np.random.default_rng(SEED); folds = np.array_split(rng.permutation(len(uw)), 5)
def cv_eval(fitpred):
    pred = np.empty(len(uw))
    for f in folds:
        tr = np.setdiff1d(np.arange(len(uw)), f); pred[f] = fitpred(uw.iloc[tr], uw.iloc[f])
    y = uw.penetration.to_numpy()
    return 1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum(), (pred * uw.households).sum()
def logsmear(tr, te):
    m = sm.OLS(np.log(tr.penetration), design(tr, X13)).fit(); return np.exp(m.predict(design(te, X13))) * np.mean(np.exp(m.resid))
cands = {
    "OLS, income + education (CP12)": lambda tr, te: sm.OLS(tr.penetration, design(tr, two)).fit().predict(design(te, two)),
    "OLS, 13 census variables": lambda tr, te: sm.OLS(tr.penetration, design(tr, X13)).fit().predict(design(te, X13)),
    "WLS by households, 13 variables": lambda tr, te: sm.WLS(tr.penetration, design(tr, X13), weights=tr.households).fit().predict(design(te, X13)),
    "Poisson with household offset, 13 variables": lambda tr, te: sm.GLM(tr.orders_all_time, design(tr, X13), family=sm.families.Poisson(), offset=np.log(tr.households)).fit().predict(design(te, X13)),
    "Log-penetration OLS + smearing, 13 variables": logsmear,
}
comp = pd.DataFrame([(k, *cv_eval(f)) for k, f in cands.items()], columns=["model", "cv_r2", "cv_predicted_orders"])
comp["actual_orders"] = uw.orders_all_time.sum()
comp["orders_gap_%"] = (comp.cv_predicted_orders / comp.actual_orders - 1) * 100
comp.round(3)
""")
nb.code("""
fig, ax = plt.subplots(figsize=(9, 3.8))
order = comp.sort_values("cv_r2")
chosen = "WLS by households, 13 variables"
cols = [FAVOURABLE_TEAL if m == chosen else BLUE for m in order.model]
ax.barh(order.model, order.cv_r2.clip(lower=0), color=cols, height=0.55)
for i, (r2, gap) in enumerate(zip(order.cv_r2, order["orders_gap_%"])):
    ax.text(max(r2, 0) + 0.01, i, f"R² {r2:.2f}  |  orders {gap:+.0f}% vs actual".replace("-0%", "0%").replace("+0%", "0%"), va="center", fontsize=9, color=INK)
ax.set_xlim(0, 0.85); ax.set_xlabel("Out-of-fold R² on the penetration scale (5-fold)"); ax.set_ylabel("Model")
ax.set_title("The household-weighted model predicts well and reconciles orders")
viz.subtitle(ax, "Chosen model in teal; label shows predicted vs actual total orders")
viz.save(fig, "model_comparison", "05")
""")
nb.md("### Score every zip (all-zip universe, approved Q8)")
nb.code("""
a = z[z.in_all_zip_universe].dropna(subset=X13).reset_index(drop=True)
# With zero-order zips included a linear model predicts negative penetration for about a third of zips, so the
# scoring model is chosen again on this universe: floored WLS vs Poisson with a household offset.
rng2 = np.random.default_rng(SEED); folds2 = np.array_split(rng2.permutation(len(a)), 5)
def cv_all_zip(fitpred):
    pred = np.empty(len(a))
    for f in folds2:
        tr = np.setdiff1d(np.arange(len(a)), f); pred[f] = fitpred(a.iloc[tr], a.iloc[f])
    y = a.penetration.to_numpy()
    return 1 - ((y - pred) ** 2).sum() / ((y - y.mean()) ** 2).sum(), (pred * a.households).sum(), int((pred < 0).sum())
wls_raw = lambda tr, te: sm.WLS(tr.penetration, design(tr, X13), weights=tr.households).fit().predict(design(te, X13))
poisson = lambda tr, te: sm.GLM(tr.orders_all_time, design(tr, X13), family=sm.families.Poisson(), offset=np.log(tr.households)).fit().predict(design(te, X13))
comp_all = pd.DataFrame([("WLS by households (raw)", *cv_all_zip(wls_raw)),
                         ("WLS by households, floored at 0", *cv_all_zip(lambda tr, te: wls_raw(tr, te).clip(lower=0))),
                         ("Poisson with household offset", *cv_all_zip(poisson))],
                        columns=["model", "cv_r2", "cv_predicted_orders", "negative_predictions"])
comp_all["orders_gap_%"] = (comp_all.cv_predicted_orders / a.orders_all_time.sum() - 1) * 100
display(comp_all.round(3))
final = sm.GLM(a.orders_all_time, design(a, X13), family=sm.families.Poisson(), offset=np.log(a.households)).fit(scale="X2")
a["pen_hat"] = final.predict(design(a, X13))
a["expected_orders"] = a.pen_hat * a.households
a["residual_orders"] = a.orders_all_time - a.expected_orders
a["potential_orders"] = (-a.residual_orders).clip(lower=0)
a["potential_rank"] = a.potential_orders.rank(ascending=False, method="first").astype(int)
n = len(a); pos = (a.potential_orders > 0).sum()
a["tier"] = np.select([a.potential_rank <= 0.10 * n, a.potential_rank <= 0.30 * n, a.potential_orders > 0],
                      ["High potential", "Medium potential", "Low potential"], "At or above expected")
print(f"all-zip universe: {n:,} zips ({(a.orders_all_time == 0).sum():,} with no orders); scoring model: Poisson with household offset "
      f"(quasi-Poisson dispersion {final.scale:.1f}); CV R² {comp_all.cv_r2.iloc[2]:.3f}")
print(f"expected {a.expected_orders.sum():,.0f} vs actual {a.orders_all_time.sum():,} orders (reconciles by construction)")
top_share = a.loc[a.tier == "High potential", "potential_orders"].sum() / a.potential_orders.sum()
print(f"total potential {a.potential_orders.sum():,.0f} orders; top-decile zips hold {top_share:.1%}")
a.groupby("tier").agg(zips=("zcta5", "size"), households=("households", "sum"), orders=("orders_all_time", "sum"),
                      expected=("expected_orders", "sum"), potential=("potential_orders", "sum")).round(0)
""")
nb.code("""
st = a.groupby("Stab").agg(potential=("potential_orders", "sum"), orders=("orders_all_time", "sum"), expected=("expected_orders", "sum"))
st["actual_vs_expected"] = st.orders / st.expected
top = st.sort_values("potential", ascending=False).head(15)[::-1]
fig, ax = plt.subplots(figsize=(8, 5))
ax.barh(top.index, top.potential, color=BLUE, height=0.6)
for i, (p, r) in enumerate(zip(top.potential, top.actual_vs_expected)):
    ax.text(p + top.potential.max() * 0.01, i, f"{p:,.0f}  ({r:.0%} of expected)", va="center", fontsize=8.5, color=INK)
ax.set_xlim(0, top.potential.max() * 1.35); ax.xaxis.set_major_formatter(viz.fmt_thousands())
ax.set_xlabel("Potential orders (expected minus actual, under-penetrated zips)"); ax.set_ylabel("State")
lead = st.potential.idxmax(); lead_share = st.potential.max() / st.potential.sum()
ax.set_title(f"{ {'CA': 'California'}.get(lead, lead)} alone holds {lead_share:.0%} of the national order gap")
viz.subtitle(ax, "Top 15 states by potential orders; label shows actual orders as a share of expected")
viz.save(fig, "potential_by_state", "05")
""")
nb.md("### H9 — Do the gaps cluster in space?")
nb.code("""
a["resid_pen"] = a.penetration - a.pen_hat
mi = rg.morans_i(a.resid_pen.to_numpy(), a.Latitude.to_numpy(), a.Longitude.to_numpy(), k=8, permutations=999)
print(f"Moran's I = {mi['I']:.3f} (expected {mi['expected']:.5f}; permutation mean {mi['perm_mean']:.4f}, sd {mi['perm_sd']:.4f}); p = {mi['p_value']:.3f}")
ratio = np.log2((a.orders_all_time + 1) / (a.expected_orders + 1)).clip(-3, 3)
fig, ax = plt.subplots(figsize=(10, 5.6))
cont = a[(a.Longitude > -125) & (a.Longitude < -66) & (a.Latitude > 24) & (a.Latitude < 50)]
r = ratio[cont.index]
from matplotlib.colors import LinearSegmentedColormap
cmap = LinearSegmentedColormap.from_list("div", [VERMILLION, "#F2F2F2", BLUE])
sc = ax.scatter(cont.Longitude, cont.Latitude, c=r, cmap=cmap, vmin=-3, vmax=3, s=3, edgecolors="none")
cb = fig.colorbar(sc, ax=ax, fraction=0.025, pad=0.01); cb.set_label("log2(actual / expected orders)", color=MUTED)
cb.set_ticks([-3, -1, 0, 1, 3]); cb.set_ticklabels(["1/8", "1/2", "as expected", "2x", "8x"])
ax.set_xlabel("Longitude"); ax.set_ylabel("Latitude"); ax.set_aspect(1.25)
ax.set_title("Under-penetrated zips form regional clusters, not random speckle")
viz.subtitle(ax, f"Actual vs expected orders by zip (vermillion = below expected); Moran's I {mi['I']:.2f}, p {mi['p_value']:.3f}")
viz.save(fig, "residual_map", "05")
""")
nb.md("## Conclusion")
nb.code("""
b_ok = bool((betas.ci_low > 0).all())
h3 = b_ok and m2.rsquared >= 0.20 and abs(m2.rsquared - cv2) <= 0.05
h4 = bool((vif2 >= 2).all()) and delta < 0.05
h9 = mi["I"] > 0 and mi["p_value"] < 0.01 and top_share >= 0.20
display(report.record("H3", "P3 Market Penetration", "Zip penetration rises with median household income and college education",
    "Supported if both standardised beta > 0 (95% CI excludes 0), R² >= 0.20 and CV R² within 0.05 of in-sample",
    {"beta_income": betas.beta[0], "beta_education": betas.beta[1], "r2": m2.rsquared, "cv_r2": cv2}, rg.verdict(h3),
    "Conditional on >= 1 order (CP11 universe); association, not causation.", "05"))
display(report.record("H4", "P3 Market Penetration", "Income and education overlap, so the second predictor adds little",
    "Supported if VIF >= 2 and delta R² from the second predictor < 0.05",
    {"vif": float(vif2.iloc[0]), "delta_r2": delta, "corr_income_education": float(u[two].corr().iloc[0, 1])}, rg.verdict(h4),
    "VIF of 2.1 is moderate; both coefficients stay precisely estimated.", "05"))
display(report.record("H9", "P3 Market Penetration", "Under-penetrated zips cluster geographically (addressable target markets)",
    "Supported if Moran's I > 0 with p < 0.01 and top-decile potential zips hold >= 20% of potential orders",
    {"morans_i": mi["I"], "p_value": mi["p_value"], "top_decile_share_of_potential": top_share,
     "total_potential_orders": float(a.potential_orders.sum())}, rg.verdict(h9),
    "Potential is relative to similar zips, not a market-size estimate; Poisson scoring model is over-dispersed.", "05"))
""")
nb.code("""
keep = ["zcta5", "ZIPName", "County", "Stab", "Latitude", "Longitude", "households", "orders_all_time", "penetration",
        "in_chapter_universe", "pen_hat", "expected_orders", "residual_orders", "potential_orders", "potential_rank", "tier"]
a[keep].to_parquet(DATA / "nb05_zip_scores.parquet", index=False)
comp.to_parquet(DATA / "nb05_model_comparison.parquet", index=False)
pd.concat([b3.assign(model="three predictors"), betas.assign(model="income + education")]).to_parquet(DATA / "nb05_betas.parquet", index=False)
coef = pd.DataFrame({"term": final.params.index, "rate_ratio": np.exp(final.params.values), "estimate": final.params.values,
                     "se": final.bse.values, "p_value": final.pvalues.values})
coef.to_parquet(DATA / "nb05_scoring_coefficients.parquet", index=False)
comp_all.to_parquet(DATA / "nb05_model_comparison_all_zip.parquet", index=False)
st.reset_index().to_parquet(DATA / "nb05_state_potential.parquet", index=False)
pd.DataFrame([mi]).to_parquet(DATA / "nb05_morans_i.parquet", index=False)
coef.round(6)
""")
nb.md("""
**H3 — Supported.** Income and education both raise penetration (standardised β ≈ +0.26 and +0.33, tight CIs),
together explaining about 30% of the variation, and the model holds out of sample (CV R² ≈ in-sample).

**H4 — Supported.** Income and education correlate at r ≈ 0.65 (VIF 2.1); adding the second predictor to the better
single one adds only about 0.03 of R². They are one "affluence" signal, not two independent levers.

**H9 — Supported.** Residual penetration is strongly spatially clustered (Moran's I ≈ 0.4, far above its permutation
distribution), and the top 10% of zips by potential hold the large majority of all potential orders. The gap is
concentrated, so it can be targeted.

Choosing the model mattered twice. In the chapter universe the household-weighted model with 13 census variables
predicts penetration almost as well as the best unweighted model out of sample, and reconciles to actual orders — the
unweighted lines over-predict by 11-12%, because small zips count as much as large ones (finding F1 from Phase 1).
Once zero-order zips are added for the target list, any linear model predicts negative penetration for about a third of
zips; flooring them over-states orders by about 8%. The Poisson model with a household offset never goes negative and
reconciles orders by construction, so it scores the target list, at the cost of a lower R² (about 0.39 vs 0.50).

## Recommendations
1. **Use the High-potential tier as the expansion and targeted-marketing list**; prioritise by potential orders.
   California alone holds about a third of the national gap and is the first market to test.
2. **Treat income, education and home value as one affluence signal** when building audiences — do not stack them.
3. **Use the Python zip scores, not the one-variable DAX line, for expected orders and potential** (Phase 4 imports them).
4. Test a geo-targeted campaign in a sample of High-potential zips against matched controls before rolling out.

**Data caveats:** potential is relative to similar zips that already buy (a benchmark, not a market-size estimate);
3.4% of orders lack a census zip; the scoring model is over-dispersed (quasi-Poisson errors used); census data are
cross-sectional, so the relationships are associations.
""")

if __name__ == "__main__":
    print(nb.write())
