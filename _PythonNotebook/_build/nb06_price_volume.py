from nb import SETUP, Notebook

nb = Notebook("06_price_volume.ipynb")
nb.md("""
# 06 — Price and volume: how much volume does a price cut buy?

## Introduction and hypotheses
Reference patterns CP4 and CP5 explore the price–volume relationship: first where volume sits by product group and
price, then a best-fit line through monthly average realised price and monthly units for books whose full price is $20.
The decision is **discount depth and price-point policy**.

| ID | Hypothesis | Test | Decision rule (fixed in the plan) |
|---|---|---|---|
| H5 | For comparable books (full price $20), lower realised monthly price coincides with higher units sold | OLS and log-log elasticity with HAC errors and month controls | **Supported** if the slope < 0 with a 95% CI excluding 0; **Partly** if negative but the CI includes 0; else **Rejected** |
""")
nb.md("""
## Review
CP4 counts order lines by group and full price (log scales, so zero-price items are excluded). CP5 summarises BOOK at
$20 by month and fits units on average price; the chapter calls the relationship weak and noisy and warns that
promotions, seasonality and inventory also drive volume. Monthly observations are serially correlated, so ordinary
standard errors are too optimistic: Newey–West (HAC) errors are used. The log-log slope is the price elasticity
(below −1 = elastic).
""")
nb.md("""
## Methodology
* Unit: calendar month with BOOK $20 sales (76 months, Dec 2009 – Aug 2016). Average price = AVERAGE(UnitPrice) at
  4 dp (identical to the DAX measure).
* T17: OLS units ~ price; log-log elasticity; both with HAC errors (3 lags).
* T18: controlled model log(units) ~ log(price) + trend + month of year + mean campaign discount, HAC errors.
* T16: CP4 price-frequency map; elasticity by product group (groups with ≥ 24 months and varying price).
* Residual review: months the price line misses most.
""")
nb.code(SETUP + """
import statsmodels.formula.api as smf
b = io.load_layer("book20_monthly")
pf = io.load_layer("price_frequency"); pm = io.load_layer("product_monthly")
b["log_units"], b["log_price"] = np.log(b.units), np.log(b.avg_price)
print(f"BOOK $20: {len(b)} months, {b.units.sum():,} units, price {b.avg_price.min():.2f}-{b.avg_price.max():.2f}")
""")
nb.md("## Analysis\n### CP4 — Where does volume sit by price?")
nb.code("""
top = pf.groupby("GroupName").order_lines.sum().sort_values(ascending=False)
main = list(top.index[:5])
fig, ax = plt.subplots(figsize=(9, 5))
for i, g in enumerate(main):
    d = pf[pf.GroupName == g]
    ax.scatter(d.FullPrice, d.order_lines, s=22, color=CATEGORICAL[i], label=f"{g.title()} ({top[g]:,} lines)", alpha=0.8, edgecolors="white", linewidths=0.4)
o = pf[~pf.GroupName.isin(main)]
ax.scatter(o.FullPrice, o.order_lines, s=18, color=GREY, label=f"Other groups ({o.order_lines.sum():,} lines)", alpha=0.7, edgecolors="white", linewidths=0.4)
ax.set_xscale("log"); ax.set_yscale("log"); ax.xaxis.set_major_formatter(viz.fmt_money()); ax.yaxis.set_major_formatter(viz.fmt_thousands())
ax.set_xlabel("Full price (log scale)"); ax.set_ylabel("Order lines (log scale)")
ax.set_title("Most order lines sit below $50; only Artwork sells at high full prices")
viz.subtitle(ax, "Order lines by product group and full price, full price > $0 (reference pattern CP4)")
ax.legend(fontsize=8.5, loc="lower left")
viz.save(fig, "price_frequency", "06")
""")
nb.md("### CP5 — BOOK at $20: the monthly best-fit line")
nb.code("""
lin = rg.ols(b, "units", ["avg_price"], hac_lags=3)
loglog = rg.ols(b, "log_units", ["log_price"], hac_lags=3)
ctrl = smf.ols("log_units ~ log_price + t + C(month) + discount_mean", b).fit(cov_type="HAC", cov_kwds={"maxlags": 3})
s_lin, s_log = rg.slope_summary(lin, "avg_price"), rg.slope_summary(loglog, "log_price")
s_ctrl = dict(estimate=ctrl.params["log_price"], ci_low=ctrl.conf_int().loc["log_price", 0], ci_high=ctrl.conf_int().loc["log_price", 1],
              p_value=ctrl.pvalues["log_price"], r2=ctrl.rsquared)
models = pd.DataFrame([("Linear: units per $1", s_lin), ("Log-log elasticity", s_log), ("Log-log + trend, month, discount", s_ctrl)])
models = pd.DataFrame([dict(model=m, **{k: v[k] for k in ["estimate", "ci_low", "ci_high", "p_value", "r2"]}) for m, v in models.values])
print(f"discount control: {ctrl.params['discount_mean']:+.4f} per point (p = {ctrl.pvalues['discount_mean']:.2f}); price-discount correlation {b[['avg_price', 'discount_mean']].corr().iloc[0, 1]:.2f}")
models
""")
nb.code("""
fig, ax = plt.subplots(figsize=(8, 4.8))
ax.scatter(b.avg_price, b.units, s=30, color=BLUE, alpha=0.75, edgecolors="white", label="Month")
xs = np.linspace(b.avg_price.min(), b.avg_price.max(), 50)
ax.plot(xs, lin.params["const"] + lin.params["avg_price"] * xs, color=VERMILLION, lw=2,
        label=f"Best-fit line: {lin.params['avg_price']:+.1f} units per $1 (R² {lin.rsquared:.2f})")
for _, r in b.nlargest(3, "units").iterrows():
    ax.annotate(r.period.strftime("%b %Y"), (r.avg_price, r.units), xytext=(6, 0), textcoords="offset points", fontsize=8, color=INK, va="center")
from matplotlib.ticker import MultipleLocator
ax.xaxis.set_major_locator(MultipleLocator(5)); ax.xaxis.set_major_formatter(viz.fmt_money()); ax.set_xlabel("Average realised price in the month"); ax.set_ylabel("Units sold in the month")
ax.set_title("Cheaper months sell more books - but the line is weak")
viz.subtitle(ax, f"BOOK at full price $20, {len(b)} months (reference pattern CP5); HAC 95% CI for the slope includes zero")
ax.legend(fontsize=9, loc="upper right")
viz.save(fig, "book20_fit", "06")
""")
nb.code("""
fig, axes = plt.subplots(2, 1, figsize=(10, 5.6), sharex=True)
axes[0].plot(b.period, b.avg_price, color=BLUE, marker="o", ms=3); axes[0].yaxis.set_major_formatter(viz.fmt_money())
axes[0].set_title("Average realised price"); axes[0].set_ylabel("Price"); axes[0].set_xlabel(" ")
axes[1].bar(b.period, b.units, width=20, color=BLUE); axes[1].set_title("Units sold"); axes[1].set_ylabel("Units"); axes[1].set_xlabel("Month")
fig.suptitle("Price and volume move month to month for reasons beyond price", x=0.06, ha="left", fontsize=12, fontweight="bold", color=INK)
fig.tight_layout()
viz.save(fig, "book20_timeseries", "06")
""")
nb.md("### Months the price line misses most")
nb.code("""
b["expected_units"] = lin.params["const"] + lin.params["avg_price"] * b.avg_price
b["residual"] = b.units - b.expected_units
b.reindex(b.residual.abs().sort_values(ascending=False).index).head(8)[["period", "avg_price", "units", "expected_units", "residual", "discount_mean", "products"]].round(2)
""")
nb.md("### T16 — Elasticity by product group")
nb.code("""
rows = []
for g, d in pm.groupby("GroupName"):
    d = d[(d.units > 0) & (d.avg_price > 0)]
    if len(d) < 24 or d.avg_price.nunique() < 3:
        continue
    d = d.assign(lu=np.log(d.units), lp=np.log(d.avg_price))
    r = rg.ols(d, "lu", ["lp"], hac_lags=3); s = rg.slope_summary(r, "lp")
    rows.append(dict(group=g, months=len(d), elasticity=s["estimate"], ci_low=s["ci_low"], ci_high=s["ci_high"], p_value=s["p_value"], r2=s["r2"]))
el = pd.DataFrame(rows).sort_values("elasticity")
fig, ax = plt.subplots(figsize=(8, 4))
yy = np.arange(len(el))
cols = [FAVOURABLE_TEAL if (h < 0) else (VERMILLION if l > 0 else BLUE) for l, h in zip(el.ci_low, el.ci_high)]
ax.errorbar(el.elasticity, yy, xerr=[el.elasticity - el.ci_low, el.ci_high - el.elasticity], fmt="none", ecolor=GREY, capsize=3)
ax.scatter(el.elasticity, yy, s=60, c=cols, zorder=3)
for v, y0 in zip(el.elasticity, yy):
    ax.text(v, y0 + 0.25, f"{v:+.2f}", ha="center", fontsize=8.5, color=INK)
ax.axvline(0, color=GREY, lw=1); ax.axvline(-1, color=GREY, lw=1, ls=":")
ax.text(-1, len(el) - 0.35, "elastic below -1", ha="right", fontsize=8.5, color=INK)
ax.set_yticks(yy, el.group.str.title()); ax.set_ylim(-0.6, len(el) - 0.1)
ax.set_xlabel("Price elasticity (log-log slope, 95% HAC CI)"); ax.set_ylabel("Product group")
ax.set_title("Only some groups show a reliable price response")
viz.subtitle(ax, "Monthly log units on log average price; teal = CI entirely below zero, vermillion = entirely above")
viz.save(fig, "elasticity_by_group", "06")
el.round(3)
""")
nb.md("## Conclusion")
nb.code("""
supported = s_lin["estimate"] < 0 and s_lin["ci_high"] < 0
partly = (not supported) and s_lin["estimate"] < 0
report.record("H5", "P4 Price & Volume", "For $20 books, lower realised monthly price coincides with higher units sold",
              "Supported if slope < 0 with 95% CI excluding 0 (HAC); Partly if negative but CI includes 0; else Rejected",
              {"slope_units_per_dollar": s_lin["estimate"], "slope_ci_low": s_lin["ci_low"], "slope_ci_high": s_lin["ci_high"],
               "elasticity": s_log["estimate"], "elasticity_ci_high": s_log["ci_high"], "elasticity_controlled": s_ctrl["estimate"],
               "elasticity_controlled_ci_high": s_ctrl["ci_high"], "r2": s_lin["r2"]},
              rg.verdict(supported, partly), "76 months; price varies partly through promotions and product mix; association, not a demand curve.", "06")
""")
nb.code("""
b.to_parquet(DATA / "nb06_book20_fit.parquet", index=False)
models.to_parquet(DATA / "nb06_book20_models.parquet", index=False)
el.to_parquet(DATA / "nb06_elasticity_by_group.parquet", index=False)
""")
nb.md("""
**H5 — Partly supported.** The direction is right — each $1 lower average price goes with about 5.7 more units a month,
and the log-log elasticity is about −0.8 — but the evidence is weak. With serial-correlation-robust errors the linear
slope's 95% interval includes zero, the straight line explains only 11% of monthly variation, and once trend,
seasonality and campaign discount are controlled the elasticity's interval also includes zero. Demand for $20 books
looks inelastic (|elasticity| < 1): a price cut buys proportionally less volume than it gives up in price.

Most of the months the line misses are winter months (December to March) selling far above expectation at ordinary
prices of about $17.70, which points to seasonality and campaigns rather than price; the single largest miss is a $6
clearance month (July 2016). Across product groups the price response differs in sign and size: Apparel is elastic
(about −1.8, interval below −0.8), Artwork is inelastic (about −0.6), and Games sell *more* at higher realised prices —
a product-mix effect, not a demand curve. A single discount policy would be wrong.

## Recommendations
1. **Do not use deep discounts on $20 books to drive volume**: the evidence points to inelastic demand, so discounts
   most likely reduce revenue.
2. **Set discount policy by product group**: discounts can grow volume in Apparel (elastic); keep Artwork and Books
   near full price (inelastic); review Games pricing as a mix question.
3. **Plan stock and campaigns for the winter peak** — seasonality moves book volume more than price does.
4. **Run controlled price tests** (randomised offers by customer or region) — observational months cannot separate
   price from promotion and product mix.

**Data caveats:** 76 months with gaps; realised price mixes discounts and product mix within the $20 slice; the
relationship is an association, not a demand curve.
""")

if __name__ == "__main__":
    print(nb.write())
