"""Build the analysis layers from the offline extracts, following the reference SQL listing rules.

Layer                 Grain                                   Source pattern
daily_starts          one row per calendar day               CP1 (starts by StartDate)
zip_model             one row per census zip (ZCTA)          CP2, CP3, CP11, CP12
price_frequency       product group x full price             CP4
product_monthly       product group x month                  CP5 generalised to every group
book20_monthly        month, BOOK at full price $20          CP5, CP6 (+ campaign discount control)
fee_groups            monthly fee, 2004-05 starts            CP7, CP8, CP9, CP10
subscriber_cells      fee x market x channel x plan x start month (2004-05 starts)   subscriber-level models
survival_counts       fee band x tenure day (2004-05 starts)  Kaplan-Meier cross-check
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .config import COHORT_END, COHORT_START, FIRST_YEAR_DAYS, MIN_HOUSEHOLDS
from .io import read_raw

ZIP_COLS = {"zcta5": "str", "ZIPName": "str", "County": "str", "Stab": "str", "state": "str", "Latitude": "float",
            "Longitude": "float", "LandSQMI": "float", "TotPop": "int", "MedianAge": "float", "TotHHs": "int",
            "MedianHHInc": "float", "AvgHHInc": "float", "pctNumHHPubAssist": "float", "PCI": "float", "pctPoor": "float",
            "pctUnemployedCLF": "float", "pctWorkAtHome": "float", "pctHHsWithKids": "float", "AvgHHSize": "float",
            "pctHighSchoolOrMore": "float", "pctBachelorsormore": "float", "pctOwnerOcc": "float", "MedianHValue": "float"}
CENSUS_X = ["pctBachelorsormore", "pctNumHHPubAssist", "MedianHHInc", "PCI", "pctPoor", "pctUnemployedCLF", "pctOwnerOcc",
            "MedianHValue", "pctHighSchoolOrMore", "pctHHsWithKids", "AvgHHSize", "pctWorkAtHome", "MedianAge"]
FEE_BANDS = [(-0.01, 25, "Up to $25"), (25, 35, "$26-$35"), (35, 45, "$36-$45"), (45, 60, "$46-$60"), (60, 1e9, "Over $60")]


def load_sources() -> dict[str, pd.DataFrame]:
    src = {
        "calendar": read_raw("Calendar", {"Date": "date", "DOW": "str", "DOWint": "int", "Year": "int", "Month": "int",
                                          "NumHolidays": "int", "HolidayName": "str", "hol_National": "str"}),
        "subscribers": read_raw("Subscribers", {"SubscriberId": "int", "RatePlan": "str", "MonthlyFee": "float", "Market": "str",
                                                "Channel": "str", "StartDate": "date", "StopDate": "date", "StopType": "str",
                                                "Tenure": "int", "IsActive": "int"}),
        "orders": read_raw("Orders", {"OrderId": "int", "CustomerId": "int", "CampaignId": "int", "OrderDate": "date",
                                      "ZipCode": "str", "TotalPrice": "float"}),
        "orderlines": read_raw("OrderLines", {"OrderLineId": "int", "OrderId": "int", "ProductId": "int", "UnitPrice": "float",
                                              "NumUnits": "int", "TotalPrice": "float"}),
        "products": read_raw("Products", {"ProductId": "int", "GroupName": "str", "FullPrice": "float"}),
        "campaigns": read_raw("Campaigns", {"CampaignId": "int", "Channel": "str", "Discount": "int", "FreeShppingFlag": "str"}),
        "zipcensus": read_raw("ZipCensus", ZIP_COLS),
    }
    s = src["subscribers"]
    s["cohort"] = s["StartDate"].between(COHORT_START, COHORT_END)
    s["first_year_stop"] = (s["Tenure"] < FIRST_YEAR_DAYS).fillna(False) & (s["StopType"] != "")
    return src


def round_half_away(x: np.ndarray, dp: int = 4) -> np.ndarray:
    """Fixed Decimal rounding used by DAX AVERAGE over currency columns (half away from zero)."""
    f = 10 ** dp
    return np.sign(x) * np.floor(np.abs(x) * f + 0.5) / f


def daily_starts(src) -> pd.DataFrame:
    s, cal = src["subscribers"], src["calendar"]
    first, last = s["StartDate"].min(), s["StartDate"].max()
    d = cal[(cal["Date"] >= first) & (cal["Date"] <= last)].copy()
    cnt = s.groupby("StartDate").size()
    d["starts"] = d["Date"].map(cnt).fillna(0).astype(int)
    d["is_holiday"] = (d["hol_National"] != "").astype(int)
    for k in (7, 14, 28):
        d[f"ma{k}"] = d["starts"].rolling(k).mean()  # trailing, as the DAX measures
    d = d.rename(columns={"Date": "date", "DOW": "dow", "DOWint": "dow_int", "Year": "year", "Month": "month"})
    d[["year", "month", "dow_int"]] = d[["year", "month", "dow_int"]].astype("int64")  # every calendar day has them
    return d[["date", "year", "month", "dow", "dow_int", "is_holiday", "HolidayName", "starts", "ma7", "ma14", "ma28"]]


def zip_model(src) -> pd.DataFrame:
    z = src["zipcensus"].copy()
    orders = src["orders"].groupby("ZipCode").size().rename("orders_all_time")
    z = z.merge(orders, left_on="zcta5", right_index=True, how="left")
    z["orders_all_time"] = z["orders_all_time"].fillna(0).astype(int)
    z["households"] = z["TotHHs"].astype("float64")
    z["penetration"] = np.where(z["households"] > 0, z["orders_all_time"] / z["households"], np.nan)
    z["in_chapter_universe"] = (z["households"] >= MIN_HOUSEHOLDS) & (z["orders_all_time"] > 0)  # CP11 rule
    z["in_all_zip_universe"] = z["households"] >= MIN_HOUSEHOLDS                                   # Q8 sensitivity
    return z


def order_lines_enriched(src) -> pd.DataFrame:
    ol, o, p, c = src["orderlines"], src["orders"], src["products"], src["campaigns"]
    x = ol.merge(o[["OrderId", "OrderDate", "CampaignId", "ZipCode"]], on="OrderId", how="left")
    x = x.merge(p, on="ProductId", how="left").merge(c[["CampaignId", "Discount", "FreeShppingFlag"]], on="CampaignId", how="left")
    x["year"], x["month"] = x["OrderDate"].dt.year, x["OrderDate"].dt.month
    x["period"] = x["OrderDate"].dt.to_period("M").dt.to_timestamp()
    return x


def price_frequency(x: pd.DataFrame) -> pd.DataFrame:
    g = x[x["FullPrice"] > 0].groupby(["GroupName", "FullPrice"]).agg(order_lines=("OrderLineId", "size"), units=("NumUnits", "sum"))
    return g.reset_index().sort_values("order_lines", ascending=False)


def _monthly(x: pd.DataFrame, keys) -> pd.DataFrame:
    g = x.groupby(keys).agg(order_lines=("OrderLineId", "size"), units=("NumUnits", "sum"), price_sum=("UnitPrice", "sum"),
                            products=("ProductId", "nunique"), discount_mean=("Discount", "mean"),
                            discounted_share=("Discount", lambda v: float((v > 0).mean())))
    g = g.reset_index()
    g["avg_price"] = round_half_away(g["price_sum"].to_numpy() / g["order_lines"].to_numpy())  # AVERAGE(UnitPrice), 4 dp
    return g.drop(columns="price_sum")


def product_monthly(x: pd.DataFrame) -> pd.DataFrame:
    return _monthly(x, ["GroupName", "year", "month", "period"])


def book20_monthly(x: pd.DataFrame) -> pd.DataFrame:
    b = x[(x["GroupName"] == "BOOK") & (x["FullPrice"] == 20)]
    m = _monthly(b, ["year", "month", "period"]).sort_values("period").reset_index(drop=True)
    m["t"] = np.arange(len(m))
    return m


def fee_groups(src) -> pd.DataFrame:
    s = src["subscribers"]
    c = s[s["cohort"]]
    g = c.groupby("MonthlyFee").agg(subscribers=("SubscriberId", "size"), first_year_stops=("first_year_stop", "sum"),
                                    stops_cp9=("Tenure", lambda t: int((t < 364).sum())))
    g = g.reset_index().rename(columns={"MonthlyFee": "monthly_fee"})
    g["stop_rate"] = g["first_year_stops"] / g["subscribers"]
    g["stop_rate_cp9"] = g["stops_cp9"] / g["subscribers"]
    return g


def fee_band(fee: pd.Series) -> pd.Series:
    out = pd.Series(pd.NA, index=fee.index, dtype="object")
    for lo, hi, lab in FEE_BANDS:
        out[(fee > lo) & (fee <= hi)] = lab
    return out


def subscriber_cells(src) -> pd.DataFrame:
    s = src["subscribers"]
    c = s[s["cohort"]].copy()
    c["start_year"] = c["StartDate"].dt.year
    c["start_month"] = c["StartDate"].dt.month
    keys = ["MonthlyFee", "Market", "Channel", "RatePlan", "start_year", "start_month"]
    g = c.groupby(keys).agg(subscribers=("SubscriberId", "size"), first_year_stops=("first_year_stop", "sum")).reset_index()
    g["fee_band"] = fee_band(g["MonthlyFee"])
    return g


def survival_counts(src) -> pd.DataFrame:
    s = src["subscribers"]
    c = s[s["cohort"] & s["Tenure"].notna()].copy()
    c["event"] = (c["StopType"] != "").astype(int)
    c["fee_band"] = fee_band(c["MonthlyFee"])
    g = c.groupby(["fee_band", "Tenure", "event"]).size().rename("subscribers").reset_index()
    return g.rename(columns={"Tenure": "tenure"})


DICTIONARY = [
    ("daily_starts", "date", "Calendar day (first to last subscriber start)"),
    ("daily_starts", "starts", "Subscribers whose StartDate is the day (CP1)"),
    ("daily_starts", "ma7 / ma14 / ma28", "Trailing moving averages of starts (as the DAX measures)"),
    ("daily_starts", "is_holiday", "1 when the Calendar lists a national holiday"),
    ("zip_model", "zcta5 ... MedianHValue", "24 census columns kept in the semantic model"),
    ("zip_model", "orders_all_time", "Orders placed from the zip (all dates) = ZipCensus[Orders (All Time)]"),
    ("zip_model", "penetration", "orders_all_time / households (CP11)"),
    ("zip_model", "in_chapter_universe", "households >= 1,000 and >= 1 order (CP11 rule)"),
    ("zip_model", "in_all_zip_universe", "households >= 1,000 incl. zero-order zips (Q8 sensitivity)"),
    ("price_frequency", "order_lines", "Order lines by product group and full price, full price > 0 (CP4)"),
    ("product_monthly", "avg_price", "AVERAGE(UnitPrice) for the month, 4 dp half away from zero (as DAX)"),
    ("product_monthly", "units", "SUM(NumUnits) for the month"),
    ("product_monthly", "discount_mean", "Mean campaign discount (%) over the month's order lines"),
    ("book20_monthly", "*", "As product_monthly for BOOK at full price $20 (CP5), t = month index"),
    ("fee_groups", "stop_rate", "First-year stops / subscribers, 2004-05 starts; stop = tenure < 365 and stop type recorded (Q4)"),
    ("fee_groups", "stop_rate_cp9", "CP9 variant (tenure < 364, no stop-type test) kept for replication only"),
    ("subscriber_cells", "*", "Counts by fee, market, channel, rate plan, start year/month (2004-05 starts)"),
    ("survival_counts", "*", "Subscribers by fee band, tenure (days) and event (1 = stopped), 2004-05 starts"),
]
