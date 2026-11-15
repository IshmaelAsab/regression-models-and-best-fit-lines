from nb import SETUP, Notebook

nb = Notebook("01_data_preparation.ipynb")
nb.md("""
# 01 — Data preparation and reconciliation

## Introduction
Every later notebook works from the analysis layers built here. The purpose is not to test a hypothesis but to guarantee
that the Python data **are the same data** the Power BI model reports: built from the offline extracts in `_Data/raw`
(no database connection), with the reference SQL listing rules, and reconciled to the DAX results exported in Phase 2.

| Check | Decision rule |
|---|---|
| D1 Totals | Orders, units, revenue, cohort subscribers, first-year stops, households, zips equal Power BI exactly |
| D2 Grains | Daily starts, fee groups, BOOK $20 months and product groups equal Power BI at every row (relative 1e-9) |
""")
nb.md("""
## Review
The twelve reference code patterns use four extracts: Subscribers (CP1, CP7–CP10), ZipCensus (CP2, CP3, CP11, CP12),
Orders + OrderLines + Products (CP4–CP6, CP11, CP12) and Calendar. Two listing issues are resolved by the approved plan:
CP9's stop definition (tenure < 364, no stop-type test) is kept only as a replication column, and CP2's moving average
is computed after sorting by X (notebook 04).
""")
nb.md("""
## Methodology
* Text fields keep empty strings; missing numbers and dates are missing (the model's convention).
* Monthly average price = AVERAGE(UnitPrice) rounded half away from zero to 4 dp (Power BI Fixed Decimal behaviour).
* First-year stop = tenure < 365 days and a stop type recorded; cohort = starts 2004-01-01 to 2005-12-31.
* Penetration universe (CP11) = zips with ≥ 1,000 households and ≥ 1 order; the all-zip universe adds zero-order zips.
* Layers are saved as parquet in `_Data/` with a data dictionary.
""")
nb.code(SETUP)
nb.md("## Analysis\n### Build the layers")
nb.code("""
src = prep.load_sources()
x = prep.order_lines_enriched(src)
layers = {
    "daily_starts": prep.daily_starts(src),
    "zip_model": prep.zip_model(src),
    "price_frequency": prep.price_frequency(x),
    "product_monthly": prep.product_monthly(x),
    "book20_monthly": prep.book20_monthly(x),
    "fee_groups": prep.fee_groups(src),
    "subscriber_cells": prep.subscriber_cells(src),
    "survival_counts": prep.survival_counts(src),
}
for name, df in layers.items():
    io.save_layer(df, name)
pd.DataFrame([(k, len(v), v.shape[1]) for k, v in layers.items()], columns=["layer", "rows", "columns"])
""")
nb.md("### D1 — Totals against Power BI (grand-total reference G01)")
nb.code("""
g01 = io.dax_reference("G01").iloc[0]
s, z = src["subscribers"], layers["zip_model"]
totals = pd.DataFrame([
    ("Orders", len(src["orders"]), g01["Orders"]),
    ("Order Lines", len(src["orderlines"]), g01["Order Lines"]),
    ("Units Sold", int(src["orderlines"]["NumUnits"].sum()), g01["Units Sold"]),
    ("Revenue", round(src["orders"]["TotalPrice"].sum(), 2), g01["Revenue"]),
    ("Cohort Subscribers", int(s["cohort"].sum()), g01["Cohort Subscribers"]),
    ("First-Year Stops", int((s["cohort"] & s["first_year_stop"]).sum()), g01["First-Year Stops"]),
    ("Households", int(z["households"].sum()), g01["Households"]),
    ("Zips", len(z), g01["Zips"]),
    ("Pen Model Zips (CP11 universe)", int(z["in_chapter_universe"].sum()), g01["Pen Model Zips"]),
    ("Fee Groups with Subscribers", len(layers["fee_groups"]), g01["Fee Groups with Subscribers"]),
], columns=["measure", "python", "power_bi"])
totals["match"] = np.isclose(totals["python"].astype(float), totals["power_bi"].astype(float), rtol=1e-12, atol=1e-6)
assert totals["match"].all(), totals
totals
""")
nb.md("### D2 — Grain-level reconciliation")
nb.code("""
def compare(name, py, ref, keys, pairs):
    m = py.merge(ref, on=keys, how="outer", indicator=True)
    rows = []
    for pcol, rcol in pairs:
        a, b = m[pcol].astype(float), m[rcol].astype(float)
        both = a.notna() & b.notna()
        rel = (a - b).abs() / np.maximum(np.maximum(a.abs(), b.abs()), 1e-300)
        rows.append(dict(check=name, measure=rcol, rows=int(both.sum()), unmatched=int((m["_merge"] != "both").sum()),
                         max_rel_diff=float(rel[both].max()) if both.any() else 0.0))
    return rows

checks = []
d = layers["daily_starts"]; d["Calendar[Date]"] = d["date"]
g04 = io.dax_reference("G04"); g04["Calendar[Date]"] = pd.to_datetime(g04["Calendar[Date]"])
checks += compare("Daily starts, Q1 2004 (G04)", d[d["date"].between("2004-01-01", "2004-03-31")], g04, ["Calendar[Date]"],
                  [("starts", "Subscriber Starts"), ("ma7", "Starts 7D MA"), ("ma28", "Starts 28D MA")])
f = layers["fee_groups"].rename(columns={"monthly_fee": "Fee Groups[Monthly Fee]"})
g10 = io.dax_reference("G10").dropna(subset=["Cohort Subscribers"])          # fees with 2004-05 starts only
g10[["First-Year Stops", "First-Year Stop Rate"]] = g10[["First-Year Stops", "First-Year Stop Rate"]].fillna(0)  # BLANK = 0 stops
checks += compare("Fee groups (G10)", f, g10, ["Fee Groups[Monthly Fee]"],
                  [("subscribers", "Cohort Subscribers"), ("first_year_stops", "First-Year Stops"), ("stop_rate", "First-Year Stop Rate")])
b = layers["book20_monthly"].rename(columns={"year": "Calendar[Year]", "month": "Calendar[Month]"})
g20 = io.dax_reference("G20").dropna(subset=["Units Sold"])
checks += compare("BOOK $20 months (G20)", b, g20, ["Calendar[Year]", "Calendar[Month]"],
                  [("avg_price", "Avg Unit Price"), ("units", "Units Sold"), ("order_lines", "Order Lines")])
pg = layers["product_monthly"].groupby("GroupName", as_index=False).agg(order_lines=("order_lines", "sum"), units=("units", "sum"))
g21 = io.dax_reference("G21").rename(columns={"Products[GroupName]": "GroupName"})
checks += compare("Product groups (G21)", pg, g21, ["GroupName"], [("order_lines", "Order Lines"), ("units", "Units Sold")])
recon = pd.DataFrame(checks)
assert (recon["unmatched"] == 0).all() and (recon["max_rel_diff"] <= 1e-9).all(), recon
recon
""")
nb.md("### Data dictionary")
nb.code("""
dd = pd.DataFrame(prep.DICTIONARY, columns=["layer", "column", "definition"])
dd["rows"] = dd["layer"].map({k: len(v) for k, v in layers.items()})
dd.to_csv(DATA / "data_dictionary.csv", index=False)
dd
""")
nb.md("""
## Conclusion
| Check | Result |
|---|---|
| D1 Totals | All ten totals equal Power BI exactly |
| D2 Grains | Daily starts, moving averages, fee groups, BOOK $20 months and product groups match at every row (relative difference ≤ 1e-9; no unmatched rows) |

## Recommendations and data caveats
* Use these layers, not fresh extracts, in notebooks 02–09 so every figure traces to the same reconciled data.
* **Caveats:** 181 subscribers have no start date and fall outside every daily layer; 3.4% of orders (6,513) have no
  census zip and are excluded from penetration; 2005 starts in the last days of December have slightly under 365 days of
  observation before the data end on 28 Dec 2006 (notebook 07 tests the sensitivity).
""")

if __name__ == "__main__":
    print(nb.write())
