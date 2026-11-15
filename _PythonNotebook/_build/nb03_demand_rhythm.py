from nb import SETUP, Notebook

nb = Notebook("03_demand_rhythm.ipynb")
nb.md("""
# 03 — Demand rhythm: when do customers start?

## Introduction and hypotheses
Daily subscriber starts are jagged. Reference pattern CP1 extracts daily starts for 2004 so that a 7-day moving
average can expose the trend hidden by weekday noise. The business question is when to time campaigns and staff
dealers, stores and call centres.

| ID | Hypothesis | Test | Decision rule (fixed in the plan) |
|---|---|---|---|
| H1 | Daily starts follow a weekly cycle, and a 7-day moving average reveals a trend hidden in raw counts | Negative-binomial GLM with day-of-week, month and holiday terms (2004) | **Supported** if day of week explains ≥ 10% of deviance and the peak/trough day ratio ≥ 1.2 |
""")
nb.md("""
## Review
CP1 counts starts per day for 2004; the chapter smooths them with a 7-day moving average in Excel. A moving average
is only meaningful when the data are ordered by the X-axis — here, time — so the order is guaranteed by the date.
Counts are over-dispersed, so a negative-binomial model (not ordinary least squares) is the appropriate regression
for the weekly effect. The techniques catalogue adds day-of-week indexing (T02), the count model (T03) and STL
decomposition / change points (T04).
""")
nb.md("""
## Methodology
* Unit of analysis: calendar day, 2004 (366 days, 1,112,707 starts); 2002–2006 for stability checks.
* T01: trailing 7-, 14- and 28-day moving averages (identical to the DAX measures).
* T02: day-of-week index = average starts on that weekday ÷ average starts per day.
* T03: negative-binomial GLM `starts ~ day of week + month + national holiday`; dispersion α estimated by maximum
  likelihood; the day-of-week share of deviance = (deviance without day of week − full deviance) ÷ null deviance.
* T04: STL decomposition (weekly period) and a binary-segmentation scan for level shifts in log daily starts.
""")
nb.code(SETUP + """
import statsmodels.api as sm, statsmodels.formula.api as smf
from statsmodels.tsa.seasonal import STL
DOW = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
d = io.load_layer("daily_starts")
d4 = d[d.year == 2004].copy()
print(f"2004: {len(d4)} days, {d4.starts.sum():,} starts, mean {d4.starts.mean():,.0f} per day")
""")
nb.md("## Analysis\n### T01 — Raw daily starts versus moving averages")
nb.code("""
fig, ax = plt.subplots(figsize=(10, 4.2))
ax.plot(d4.date, d4.starts, color=LIGHT_GREY, lw=1, label="Daily starts")
ax.plot(d4.date, d4.ma7, color=BLUE, lw=2, label="7-day average")
ax.plot(d4.date, d4.ma28, color=ORANGE, lw=2, label="28-day average")
for col, lab, c, dy in [("starts", "Daily starts", GREY, 10), ("ma7", "7-day average", BLUE, -2), ("ma28", "28-day average", ORANGE, -14)]:
    viz.label_end(ax, d4.date.iloc[-1], d4[col].iloc[-1], lab, c, dy=dy)
ax.yaxis.set_major_formatter(viz.fmt_thousands()); ax.set_xlim(d4.date.min(), d4.date.max() + pd.Timedelta(days=55))
ax.set_xlabel("Start date (2004)"); ax.set_ylabel("Subscriber starts per day")
ax.set_title("A 7-day average turns weekday noise into a readable trend")
viz.subtitle(ax, "Daily subscriber starts, 2004 (reference pattern CP1)")
ax.legend(loc="upper left", ncol=3, fontsize=9)
viz.save(fig, "daily_starts_moving_average", "03")
print(f"standard deviation: raw {d4.starts.std():,.0f}; 7-day {d4.ma7.std():,.0f}; 28-day {d4.ma28.std():,.0f}")
""")
nb.md("### T02 — Day-of-week index")
nb.code("""
dow = d4.groupby("dow").starts.agg(["mean", "size", "sum"]).reindex(DOW)
dow["index"] = dow["mean"] / d4.starts.mean()
fig, ax = plt.subplots(figsize=(8, 3.8))
colors = [VERMILLION if v == dow["index"].min() else BLUE for v in dow["index"]]
bars = ax.bar(dow.index, dow["index"], color=colors, width=0.6)
ax.axhline(1, color=GREY, lw=1, ls="--")
for b_, v in zip(bars, dow["index"]):
    ax.text(b_.get_x() + b_.get_width() / 2, v + 0.02, f"{v:.2f}", ha="center", fontsize=9, color=INK)
ax.set_ylim(0, 1.3); ax.set_xlabel("Day of week"); ax.set_ylabel("Starts vs average day (1.00 = average)")
ax.set_title("Wednesday starts run a third below an average day")
viz.subtitle(ax, "Day-of-week index of subscriber starts, 2004")
viz.save(fig, "dow_index", "03")
dow.round(3)
""")
nb.md("### Is the weekly pattern stable across years?")
nb.code("""
stab = (d[d.year.between(2002, 2006)].groupby(["year", "dow"]).starts.mean().unstack()[DOW])
stab = stab.div(stab.mean(axis=1), axis=0)
stab["peak/trough"] = stab[DOW].max(axis=1) / stab[DOW].min(axis=1)
stab["lowest day"] = stab[DOW].idxmin(axis=1)
stab.round(2)
""")
nb.md("### T03 — Negative-binomial model of daily starts")
nb.code("""
nbm = smf.negativebinomial("starts ~ C(dow) + C(month) + is_holiday", d4).fit(disp=0)
alpha = nbm.params["alpha"]
glm = lambda f: smf.glm(f, d4, family=sm.families.NegativeBinomial(alpha=alpha)).fit()
full, no_dow, null = glm("starts ~ C(dow, Treatment('Mon')) + C(month) + is_holiday"), glm("starts ~ C(month) + is_holiday"), glm("starts ~ 1")
dow_share = (no_dow.deviance - full.deviance) / null.deviance
explained = 1 - full.deviance / null.deviance
peak_trough = dow["mean"].max() / dow["mean"].min()
irr = np.exp(full.params.filter(like="dow")).rename(lambda s: s.split("T.")[1].rstrip("]"))
ci = np.exp(full.conf_int().filter(like="dow", axis=0)).rename(lambda s: s.split("T.")[1].rstrip("]"))
irr_tab = pd.DataFrame({"rate ratio vs Monday": irr, "ci_low": ci[0], "ci_high": ci[1]})
print(f"dispersion alpha = {alpha:.3f}; deviance explained by full model = {explained:.1%}; by day of week = {dow_share:.1%}")
print(f"holiday rate ratio = {np.exp(full.params['is_holiday']):.2f} (p = {full.pvalues['is_holiday']:.2f})")
irr_tab.round(3)
""")
nb.md("### T04 — Trend: STL decomposition and level shifts")
nb.code("""
span = d[d.date.between("2002-01-01", "2006-12-28")].set_index("date").starts
stl = STL(np.log1p(span), period=7, robust=True).fit()
trend = np.expm1(stl.trend)

def shifts(y, min_size=56, n=3):
    cuts, segs = [], [(0, len(y))]
    for _ in range(n):
        best = None
        for a, b in segs:
            seg = y[a:b]
            if len(seg) < 2 * min_size:
                continue
            cs, tot = np.cumsum(seg), seg.sum()
            for k in range(min_size, len(seg) - min_size):
                gain = cs[k - 1] ** 2 / k + (tot - cs[k - 1]) ** 2 / (len(seg) - k) - tot ** 2 / len(seg)
                if best is None or gain > best[0]:
                    best = (gain, a, b, a + k)
        if best is None:
            break
        _, a, b, k = best; cuts.append(k); segs.remove((a, b)); segs += [(a, k), (k, b)]
    return sorted(cuts)

ly = np.log1p(span.to_numpy(float))
cut_dates = [span.index[k] for k in shifts(ly - ly.mean())]
monthly = span.resample("MS").sum()
fig, ax = plt.subplots(figsize=(10, 4))
ax.plot(trend.index, trend.values, color=BLUE, lw=2, label="STL trend (starts per day)")
for cd in cut_dates:
    ax.axvline(cd, color=GREY, lw=1, ls=":")
    ax.text(cd, trend.max() * 1.02, cd.strftime("%b %Y"), fontsize=8, color=INK, ha="center")
ax.yaxis.set_major_formatter(viz.fmt_thousands()); ax.set_ylim(0, trend.max() * 1.12)
ax.set_xlabel("Start date"); ax.set_ylabel("Trend starts per day")
ax.set_title("Starts grew to a 2005 peak, then fell back in 2006")
viz.subtitle(ax, "STL trend of daily subscriber starts with detected level shifts (dotted), 2002-2006")
viz.save(fig, "trend_level_shifts", "03")
print("level shifts:", [c.date().isoformat() for c in cut_dates])
monthly.groupby(monthly.index.year).sum().to_frame("starts per year")
""")
nb.md("## Conclusion")
nb.code("""
h1 = dow_share >= 0.10 and peak_trough >= 1.2
report.record("H1", "P1 Demand Rhythm", "Daily starts follow a weekly cycle; a 7-day moving average reveals the hidden trend",
              "Supported if day of week explains >= 10% of deviance and peak/trough >= 1.2",
              {"dow_deviance_share": dow_share, "peak_trough_ratio": peak_trough, "peak_day": dow["index"].idxmax(),
               "trough_day": dow["index"].idxmin(), "full_model_deviance_explained": explained, "nb_alpha": alpha},
              rg.verdict(h1), "One year of daily data for the test; national holidays only; starts are by start date, not sale date.", "03")
""")
nb.code("""
dow.reset_index().assign(year=2004).to_parquet(DATA / "nb03_dow_index.parquet", index=False)
irr_tab.reset_index(names="dow").to_parquet(DATA / "nb03_dow_rate_ratios.parquet", index=False)
stab.reset_index().to_parquet(DATA / "nb03_dow_stability.parquet", index=False)
""")
nb.md("""
**H1 — Supported.** Day of week alone explains about 18% of the deviance in 2004 daily starts (rule: ≥ 10%), and the
busiest weekday (Thursday) runs 1.66 times the quietest (Wednesday) (rule: ≥ 1.2). Wednesday is the lowest day in
every year from 2002 to 2006, so the dip is structural rather than a 2004 accident — although it is narrowing (index
0.57 in 2002, 0.76 in 2006). The trend shows strong growth to a 2005 peak and a level shift down in February 2006. The 7-day average removes about a
third of the day-to-day variation and shows the seasonal shape: a slow first quarter, rising starts through the summer
and a December peak. Holidays do not move starts measurably once month and weekday are known.

## Recommendations
1. **Time acquisition campaigns to land Thursday to Monday** and avoid Wednesday launches; staff dealer and store
   channels to the same weekly profile.
2. **Report trends on the 7-day (operational) and 28-day (management) averages**, never on raw daily counts.
3. Investigate the Wednesday dip operationally (system cut-offs, store hours, dealer processes) — it is large and
   persistent, which suggests a process cause rather than customer preference.

**Data caveats:** starts are recorded by start date; 181 subscribers without a start date are excluded; holiday flags
cover national holidays only.
""")

if __name__ == "__main__":
    print(nb.write())
