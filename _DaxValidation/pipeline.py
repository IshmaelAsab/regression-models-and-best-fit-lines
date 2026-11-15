"""Rebuild every semantic-model table from the offline extracts in ..\\_Data\\raw, following the model's
Power Query steps, data types, calculated columns and calculated tables (Phase 1 model).

Type rules that matter for DAX equivalence:
  * decimal (Fixed Decimal / currency) columns are held as int64 ten-thousandths (exact, 4 dp);
  * double columns are float64; int64 columns are pandas nullable Int64;
  * NULL from the source (empty field in the bcp extract) is BLANK; empty strings do not occur.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd

RAW = Path(__file__).resolve().parent.parent / "_Data" / "raw"
PYOUT = Path(__file__).resolve().parent.parent / "_PythonNotebook" / "outputs"  # Power Query parameter PythonOutputsFolder
SCALE = 10_000  # Fixed Decimal: 4 decimal places

ZIP_KEEP = ["state", "zcta5", "ZIPName", "County", "Stab", "Latitude", "Longitude", "LandSQMI", "TotPop", "MedianAge",
            "TotHHs", "MedianHHInc", "AvgHHInc", "pctNumHHPubAssist", "PCI", "pctPoor", "pctUnemployedCLF",
            "pctWorkAtHome", "pctHHsWithKids", "AvgHHSize", "pctHighSchoolOrMore", "pctBachelorsormore", "pctOwnerOcc",
            "MedianHValue"]
ZIP_DECIMAL = ["MedianHHInc", "AvgHHInc", "PCI", "MedianHValue"]
ZIP_INT = ["TotPop", "TotHHs"]
CENSUS_CODES = ["pctBachelorsormore", "pctNumHHPubAssist", "MedianHHInc", "PCI", "pctPoor", "pctUnemployedCLF",
                "pctOwnerOcc", "MedianHValue", "pctHighSchoolOrMore", "pctHHsWithKids", "AvgHHSize", "pctWorkAtHome",
                "MedianAge"]
CENSUS_NAMES = ["% Bachelor's or more", "% HH on public assistance", "Median HH income", "Per-capita income",
                "% Below poverty line", "% Unemployed", "% Owner occupied", "Median home value", "% High school or more",
                "% HH with children", "Average HH size", "% Working at home", "Median age"]


def to_fixed(s: pd.Series) -> pd.Series:
    """Text decimal -> int64 ten-thousandths (exact). Blank stays <NA>."""
    out = pd.Series(pd.NA, index=s.index, dtype="Int64")
    ok = s.notna() & (s != "")
    vals = s[ok].astype(str)
    neg = vals.str.startswith("-")
    parts = vals.str.lstrip("-").str.split(".", n=1, expand=True)
    whole = parts[0].replace("", "0").astype("int64")  # extracts write 0.5 as ".5000"
    frac = (parts[1] if parts.shape[1] > 1 else pd.Series("", index=vals.index)).fillna("")
    frac = frac.str.ljust(4, "0").str[:4].astype("int64")  # extracts carry <= 4 dp
    v = whole * SCALE + frac
    out[ok] = np.where(neg, -v, v)
    return out


def read(table: str, usecols=None, **kw) -> pd.DataFrame:
    """All fields as text. Empty text stays "" (the model holds empty strings, e.g. Customers[Gender]);
    numeric and date conversions below turn empty fields into BLANK."""
    return pd.read_csv(RAW / f"{table}.tsv", sep="\t", usecols=usecols, dtype=str, keep_default_na=False,
                       quoting=3, **kw)


def num(s: pd.Series, kind: str) -> pd.Series:
    s = s.replace("", np.nan)
    if kind == "float":
        return s.astype("float64")
    if kind == "int":
        return s.astype("float64").astype("Int64")
    if kind == "date":
        return pd.to_datetime(s)
    raise ValueError(kind)


@dataclass
class Model:
    calendar: pd.DataFrame
    subscribers: pd.DataFrame
    orders: pd.DataFrame
    orderlines: pd.DataFrame
    products: pd.DataFrame
    customers: pd.DataFrame
    campaigns: pd.DataFrame
    zipcensus: pd.DataFrame
    fee_groups: pd.DataFrame
    census_x: pd.DataFrame
    census_y: pd.DataFrame
    fee_change: pd.DataFrame
    decile: pd.DataFrame
    checks: dict = field(default_factory=dict)
    zip_analytics: pd.DataFrame | None = None
    fee_analytics: pd.DataFrame | None = None
    bf_results: pd.DataFrame | None = None
    bf_tests: pd.DataFrame | None = None
    model_coefficients: pd.DataFrame | None = None


def build() -> Model:
    cal = read("Calendar", ["Date", "DOW", "DOWint", "Year", "Month"])
    cal["Date"] = num(cal["Date"], "date")
    for c in ["DOWint", "Year", "Month"]:
        cal[c] = num(cal[c], "int")

    sub = read("Subscribers")
    sub["StartDate"] = num(sub["StartDate"], "date")
    sub["StopDate"] = num(sub["StopDate"], "date")
    sub["MonthlyFee"] = num(sub["MonthlyFee"], "float")
    for c in ["SubscriberId", "Tenure", "IsActive"]:
        sub[c] = num(sub[c], "int")
    # calculated columns (Phase 1)
    sub["Is 2004-05 Cohort"] = ((sub["StartDate"] >= "2004-01-01") & (sub["StartDate"] <= "2005-12-31")).fillna(False).astype("int64")
    sub["Is First-Year Stop"] = ((sub["Tenure"] < 365).fillna(False) & (sub["StopType"] != "")).astype("int64")  # StopType <> ""

    orders = read("Orders", ["OrderId", "CustomerId", "CampaignId", "OrderDate", "ZipCode", "TotalPrice"])
    orders["OrderDate"] = num(orders["OrderDate"], "date")
    for c in ["OrderId", "CustomerId", "CampaignId"]:
        orders[c] = num(orders[c], "int")
    orders["TotalPrice"] = to_fixed(orders["TotalPrice"])

    ol = read("OrderLines", ["OrderLineId", "OrderId", "ProductId", "UnitPrice", "NumUnits", "TotalPrice"])
    for c in ["OrderLineId", "OrderId", "ProductId", "NumUnits"]:
        ol[c] = num(ol[c], "int")
    ol["UnitPrice"] = to_fixed(ol["UnitPrice"])
    ol["TotalPrice"] = to_fixed(ol["TotalPrice"])

    prod = read("Products", ["ProductId", "GroupName", "FullPrice"])
    prod["ProductId"] = num(prod["ProductId"], "int")
    prod["FullPrice"] = to_fixed(prod["FullPrice"])

    cust = read("Customers", ["CustomerId", "Gender"])
    cust["CustomerId"] = num(cust["CustomerId"], "int")
    camp = read("Campaigns", ["CampaignId", "Channel"])
    camp["CampaignId"] = num(camp["CampaignId"], "int")

    zc = read("ZipCensus", ZIP_KEEP)  # Power Query: Table.SelectColumns(...)
    for c in ZIP_KEEP:
        if c in ZIP_DECIMAL:
            zc[c] = to_fixed(zc[c])
        elif c in ZIP_INT:
            zc[c] = num(zc[c], "int")
        elif c in ("state", "zcta5", "ZIPName", "County", "Stab"):
            pass
        else:
            zc[c] = num(zc[c], "float")
    # calculated column ZipCensus[Orders (All Time)] = COUNTROWS ( RELATEDTABLE ( Orders ) ) -> blank when 0
    cnt = orders.groupby("ZipCode").size()
    zc["Orders (All Time)"] = zc["zcta5"].map(cnt).astype("Int64")

    fee = pd.DataFrame({"Monthly Fee": np.sort(sub["MonthlyFee"].dropna().unique())})
    cx = pd.DataFrame({"X Variable": CENSUS_NAMES, "X Code": CENSUS_CODES, "X Sort": range(1, 14)})
    cy = pd.DataFrame({"Y Variable": CENSUS_NAMES, "Y Code": CENSUS_CODES, "Y Sort": range(1, 14)})
    fch = pd.DataFrame({"Fee Change": np.arange(-20, 21, dtype="int64")})
    dec = pd.DataFrame({"Decile": np.arange(1, 11, dtype="int64")})

    m = Model(cal, sub, orders, ol, prod, cust, camp, zc, fee, cx, cy, fch, dec)
    load_python_outputs(m)
    m.checks = {
        "Calendar": len(cal), "Subscribers": len(sub), "Orders": len(orders), "OrderLines": len(ol), "Products": len(prod),
        "Customers": len(cust), "Campaigns": len(camp), "ZipCensus": len(zc), "ZipCensus columns": zc.shape[1],
        "Fee Groups": len(fee), "Revenue": int(orders["TotalPrice"].sum()) / SCALE, "Units Sold": int(ol["NumUnits"].sum()),
        "Cohort": int(sub["Is 2004-05 Cohort"].sum()),
        "First-Year Stops (cohort)": int((sub["Is 2004-05 Cohort"] & sub["Is First-Year Stop"]).sum()),
        "Subscribers without StartDate": int(sub["StartDate"].isna().sum()),
        "Orders without census zip": int((~orders["ZipCode"].isin(zc["zcta5"])).sum()),
        "Orders without customer": int((~orders["CustomerId"].isin(cust["CustomerId"])).sum()),
    }
    return m


def _csv(name: str, keep: list[str] | None = None) -> pd.DataFrame:
    """Csv.Document + PromoteHeaders + blank-to-null, as the Power Query steps of the imported tables."""
    df = pd.read_csv(PYOUT / f"{name}.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    if keep:
        df = df[keep]
    return df.replace("", np.nan)


def load_python_outputs(m: "Model") -> None:
    """Phase 4 tables (Zip Analytics, Fee Analytics, BF Results, BF Test Results, Model Coefficients)."""
    za = _csv("zip_analytics", ["zcta5", "expected_penetration", "expected_orders", "residual_orders", "potential_orders",
                                "potential_rank", "tier", "tier_sort", "actual_vs_expected"])
    for c in ["expected_penetration", "expected_orders", "residual_orders", "potential_orders", "actual_vs_expected"]:
        za[c] = za[c].astype("float64")
    for c in ["potential_rank", "tier_sort"]:
        za[c] = za[c].astype("float64").astype("Int64")
    za = za.rename(columns={"expected_penetration": "Expected Penetration", "expected_orders": "Expected Orders",
                            "residual_orders": "Residual Orders", "potential_orders": "Potential Orders",
                            "potential_rank": "Potential Rank", "tier": "Tier", "tier_sort": "Tier Sort",
                            "actual_vs_expected": "Actual vs Expected"})
    za["Scored"] = za["Expected Orders"].notna()
    m.zip_analytics = za
    fa = _csv("fee_analytics", ["monthly_fee", "eb_rate", "first_year_stop_rate_cp9", "fee_band", "in_dense_band"])
    for c in ["monthly_fee", "eb_rate", "first_year_stop_rate_cp9"]:
        fa[c] = fa[c].astype("float64")
    fa["in_dense_band"] = fa["in_dense_band"] == "True"
    fa = fa.rename(columns={"monthly_fee": "Monthly Fee", "eb_rate": "EB Stop Rate", "first_year_stop_rate_cp9": "Stop Rate CP9",
                            "fee_band": "Fee Band", "in_dense_band": "In Dense Band"})
    bands = ["Up to $25", "$26-$35", "$36-$45", "$46-$60", "Over $60"]
    fa["Fee Band Sort"] = fa["Fee Band"].map(lambda b: bands.index(b) + 1 if b in bands else 0)
    m.fee_analytics = fa
    br = _csv("bf_results")
    for c in ["item_sort", "x_value", "value"]:
        br[c] = br[c].astype("float64")
    m.bf_results = br.rename(columns={"result_set": "Result Set", "result_set_sort": "Result Set Sort", "item": "Item",
                                      "item_sort": "Item Sort", "series": "Series", "series_sort": "Series Sort",
                                      "x_value": "X Value", "value": "Value"})
    bt = pd.read_csv(PYOUT / "bf_test_results.csv", dtype=str, keep_default_na=False, encoding="utf-8")
    m.bf_tests = bt.rename(columns={"id": "ID", "pillar": "Pillar", "hypothesis": "Hypothesis", "decision_rule": "Decision Rule",
                                    "evidence": "Evidence", "verdict": "Verdict", "caveat": "Caveat", "notebook": "Notebook",
                                    "verdict_sort": "Verdict Sort", "hypothesis_sort": "Hypothesis Sort"})
    mc = _csv("model_coefficients")
    for c in ["estimate", "ci_low", "ci_high", "se", "p_value", "rate_ratio"]:
        mc[c] = mc[c].astype("float64")
    m.model_coefficients = mc.rename(columns={"model": "Model", "term": "Term", "estimate": "Estimate", "ci_low": "CI Low",
                                              "ci_high": "CI High", "se": "SE", "p_value": "P Value", "rate_ratio": "Rate Ratio"})


if __name__ == "__main__":
    import time
    t = time.time()
    model = build()
    for k, v in model.checks.items():
        print(f"{k:32s} {v:,}" if isinstance(v, int) else f"{k:32s} {v:,.4f}")
    print(f"built in {time.time() - t:.1f}s")
