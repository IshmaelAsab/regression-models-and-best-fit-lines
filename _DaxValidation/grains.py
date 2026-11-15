"""Test-grain specification shared by the DAX reference queries and the Python engine.

Each case = filters (outer, like slicers) + group-by columns (like visual rows) + measures.
`python grains.py` writes reference\\queries\\<id>.dax (SUMMARIZECOLUMNS + TREATAS), which
run_reference.ps1 executes against the open Power BI Desktop model.
"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
CATALOG = json.loads((HERE / "measures_catalog.json").read_text(encoding="utf-8"))
ALL = [m["name"] for m in CATALOG]

BASE = ["Subscriber Starts", "Active Subscribers", "Subscriber Stops", "Orders", "Order Lines", "Units Sold", "Revenue",
        "Avg Unit Price", "Households", "Zips", "First Start Date", "Last Start Date", "Last Order Date"]
DEMAND = ["Starts 7D MA", "Starts 28D MA", "Start Days", "Avg Starts per Day", "DOW Index", "Starts vs 7D MA %"]
REL = ["Fit n", "Fit Slope", "Fit Intercept", "Fit R²", "Fit Slope SE", "Fit r", "Fit Slope t", "Title Relationship",
       "Headline Relationship"]
REL_ZIP = ["Census X Value", "Census Y Value", "Fitted Y", "Residual Y"]
PEN = ["Orders in Census Zips", "Penetration", "Orders per 1,000 HH", "Pen Model Zips", "Pen Fit Slope", "Pen Fit Intercept",
       "Pen Fit R²", "Pen R² Income", "Pen R² Education", "Pen R² Public Assistance", "Expected Orders", "Model Orders",
       "Orders Residual", "Potential Orders", "Colour Orders Residual", "Headline Penetration"]
PRICE = ["Price Months", "Price Slope", "Price Intercept", "Price R²", "Price Slope SE", "Price Elasticity", "Expected Units",
         "Units Residual", "Book $20 Price Slope", "Book $20 Price R²", "Book $20 Elasticity", "Price RMSE", "Price MAE",
         "Price MAPE", "Headline Price"]
DEC = ["Decile Months", "Decile Actual Units", "Decile Expected Units", "Lift Top vs Bottom Decile"]
FEE = ["Cohort Subscribers", "First-Year Stops", "First-Year Stop Rate", "Stop Rate Wilson Low", "Stop Rate Wilson High",
       "Fee Groups with Subscribers", "OLS Fee Slope", "OLS Fee Intercept", "OLS Fee R²", "WLS Fee Slope", "WLS Fee Intercept",
       "WLS Fee R²", "Stop Rate per $10 Fee", "Expected Stop Rate (WLS)", "Expected Stop Rate (OLS)", "Fee Residual",
       "Avg Cohort Fee", "Small Fee Group Flag", "Headline Fee"]
SCEN = ["Fee Change Value", "Scenario Avg Fee", "Scenario Stop Rate", "Scenario Extra Stops", "Scenario Revenue at Risk",
        "Scenario Net Fee Revenue Change", "Observed Fee Min", "Observed Fee Max", "Scenario In Range", "Headline Scenario"]
NARR = ["Data As Of", "Headline Demand"]
PY_ZIP = ["Zip Expected Orders (Model)", "Zip Actual Orders (Scored)", "Zip Potential Orders (Model)", "Zip Actual vs Expected",
          "High-Potential Zips", "High-Potential Share of Gap", "Share of National Gap", "Headline Market Potential"]
RESULT_SETS = ["demand_dow_index_2004", "penetration_standardised_betas", "price_elasticity_by_group", "fee_odds_ratios",
               "fee_scenario", "quality_lift_out_of_time", "relationship_mn_lowess"]

BOOK20 = [("Products", "GroupName", ["BOOK"]), ("Products", "FullPrice", [20])]
CODES = ["pctBachelorsormore", "pctNumHHPubAssist", "MedianHHInc", "PCI", "pctPoor", "pctUnemployedCLF", "pctOwnerOcc",
         "MedianHValue", "pctHighSchoolOrMore", "pctHHsWithKids", "AvgHHSize", "pctWorkAtHome", "MedianAge"]


def dates(y, m1, m2):
    import datetime as dt
    d, out = dt.date(y, m1, 1), []
    while d.month <= m2 and d.year == y:
        out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


def date_range(a, b):
    import datetime as dt
    d, e, out = dt.date.fromisoformat(a), dt.date.fromisoformat(b), []
    while d <= e:
        out.append(d.isoformat())
        d += dt.timedelta(days=1)
    return out


CASES = [
    dict(id="G01", desc="Grand total, every measure", filters=[], group=[], measures=ALL),
    dict(id="G02", desc="By calendar year", filters=[], group=[("Calendar", "Year")],
         measures=BASE + DEMAND + FEE[:5] + NARR),
    dict(id="G03", desc="By year-month, 2004-2005", filters=[("Calendar", "Year", [2004, 2005])],
         group=[("Calendar", "Year"), ("Calendar", "Month")],
         measures=["Subscriber Starts", "Subscriber Stops", "Starts 7D MA", "Starts 28D MA", "Start Days",
                   "Avg Starts per Day", "DOW Index", "Starts vs 7D MA %", "Cohort Subscribers", "First-Year Stop Rate"]),
    dict(id="G04", desc="By day, Q1 2004", filters=[("Calendar", "Date", dates(2004, 1, 3))], group=[("Calendar", "Date")],
         measures=["Subscriber Starts", "Subscriber Stops", "Starts 7D MA", "Starts 28D MA", "Starts vs 7D MA %",
                   "Start Days", "Avg Starts per Day"]),
    dict(id="G05", desc="By day across the end of the data (future-date guards)",
         filters=[("Calendar", "Date", date_range("1958-01-01", "1958-01-31") + date_range("2006-12-15", "2007-01-15"))],
         group=[("Calendar", "Date")],
         measures=["Subscriber Starts", "Subscriber Stops", "Starts 7D MA", "Starts 28D MA", "Starts vs 7D MA %", "Start Days"]),
    dict(id="G06", desc="By day of week, 2004", filters=[("Calendar", "Year", [2004])], group=[("Calendar", "DOW")],
         measures=["Subscriber Starts", "Start Days", "Avg Starts per Day", "DOW Index", "Headline Demand"]),
    dict(id="G07", desc="By day of week, all years", filters=[], group=[("Calendar", "DOW")],
         measures=["Subscriber Starts", "Start Days", "Avg Starts per Day", "DOW Index", "Headline Demand"]),
    dict(id="G08", desc="By market", filters=[], group=[("Subscribers", "Market")],
         measures=["Subscriber Starts", "Active Subscribers", "Subscriber Stops"] + FEE + SCEN),
    dict(id="G09", desc="By channel and rate plan", filters=[], group=[("Subscribers", "Channel"), ("Subscribers", "RatePlan")],
         measures=["Subscriber Starts"] + FEE),
    dict(id="G10", desc="By monthly fee", filters=[], group=[("Fee Groups", "Monthly Fee")], measures=["Subscriber Starts"] + FEE),
    dict(id="G11", desc="By monthly fee within Smallville", filters=[("Subscribers", "Market", ["Smallville"])],
         group=[("Fee Groups", "Monthly Fee")], measures=FEE),
    dict(id="G12", desc="By fee change (what-if)", filters=[], group=[("Fee Change", "Fee Change")], measures=SCEN),
    dict(id="G13", desc="By fee change, Gotham, 2005 starts", filters=[("Subscribers", "Market", ["Gotham"]), ("Calendar", "Year", [2005])],
         group=[("Fee Change", "Fee Change")], measures=SCEN),
    dict(id="G14", desc="By state", filters=[], group=[("ZipCensus", "Stab")],
         measures=["Orders", "Households", "Zips"] + PEN + REL),
    dict(id="G15", desc="By zip within Minnesota", filters=[("ZipCensus", "Stab", ["MN"])], group=[("ZipCensus", "zcta5")],
         measures=REL_ZIP + REL + ["Orders", "Households", "Penetration", "Expected Orders", "Model Orders", "Orders Residual",
                                   "Potential Orders", "Colour Orders Residual"]),
    dict(id="G16", desc="Census X by Census Y, Minnesota", filters=[("ZipCensus", "Stab", ["MN"])],
         group=[("Census X", "X Code"), ("Census Y", "Y Code")], measures=REL),
    dict(id="G17", desc="Census X by Census Y, all states", filters=[],
         group=[("Census X", "X Code"), ("Census Y", "Y Code")], measures=REL),
    dict(id="G18", desc="Penetration by Census X, all states", filters=[], group=[("Census X", "X Code")], measures=PEN),
    dict(id="G19", desc="Penetration by Census X and state (NY, CA, TX)", filters=[("ZipCensus", "Stab", ["NY", "CA", "TX"])],
         group=[("Census X", "X Code"), ("ZipCensus", "Stab")], measures=PEN),
    dict(id="G20", desc="By year-month, BOOK at $20", filters=BOOK20, group=[("Calendar", "Year"), ("Calendar", "Month")],
         measures=["Avg Unit Price", "Units Sold", "Order Lines", "Orders", "Revenue"] + PRICE),
    dict(id="G21", desc="By product group", filters=[], group=[("Products", "GroupName")],
         measures=["Order Lines", "Units Sold", "Revenue", "Orders", "Avg Unit Price"] + PRICE),
    dict(id="G22", desc="By full price within BOOK", filters=[("Products", "GroupName", ["BOOK"])], group=[("Products", "FullPrice")],
         measures=["Order Lines", "Units Sold", "Avg Unit Price"] + PRICE),
    dict(id="G23", desc="By decile, BOOK at $20", filters=BOOK20, group=[("Decile", "Decile")], measures=DEC),
    dict(id="G24", desc="By decile and product group", filters=[], group=[("Products", "GroupName"), ("Decile", "Decile")], measures=DEC),
    dict(id="G25", desc="By customer gender", filters=[], group=[("Customers", "Gender")],
         measures=["Orders", "Revenue", "Units Sold", "Order Lines", "Avg Unit Price"]),
    dict(id="G26", desc="By campaign channel, 2014", filters=[("Calendar", "Year", [2014])], group=[("Campaigns", "Channel")],
         measures=["Orders", "Revenue", "Units Sold", "Order Lines", "Avg Unit Price", "Orders in Census Zips"]),
    # ---- Phase 4: imported Python results and their relationships
    dict(id="G27", desc="By Python target tier (tier filters ZipCensus and Orders)", filters=[], group=[("Zip Analytics", "Tier")],
         measures=["Zips", "Households", "Orders in Census Zips", "Penetration"] + PY_ZIP + ["Pen Fit R²", "Fit n"]),
    dict(id="G28", desc="By state (ZipCensus filters Zip Analytics)", filters=[], group=[("ZipCensus", "Stab")], measures=PY_ZIP),
    dict(id="G29", desc="By fee band (Fee Analytics filters Fee Groups and Subscribers)", filters=[], group=[("Fee Analytics", "Fee Band")],
         measures=["Cohort Subscribers", "First-Year Stop Rate", "EB Stop Rate", "WLS Fee Slope", "WLS Fee R²", "Fee Groups with Subscribers"]),
    dict(id="G30", desc="By monthly fee: empirical-Bayes rate", filters=[], group=[("Fee Groups", "Monthly Fee")],
         measures=["EB Stop Rate", "First-Year Stop Rate", "Cohort Subscribers"]),
    dict(id="G31", desc="Notebook results by result set, item and series", filters=[("BF Results", "Result Set", RESULT_SETS)],
         group=[("BF Results", "Result Set"), ("BF Results", "Item"), ("BF Results", "Series")], measures=["Result Value", "Result X"]),
    dict(id="G32", desc="Hypothesis register by ID", filters=[], group=[("BF Test Results", "ID")],
         measures=["Hypotheses Supported", "Hypotheses Tested", "Colour Verdict", "Headline Hypotheses"]),
    dict(id="G33", desc="Model coefficients by model and term", filters=[], group=[("Model Coefficients", "Model"), ("Model Coefficients", "Term")],
         measures=["Coefficient"]),
    dict(id="G34", desc="High tier within California (both relationship directions at once)",
         filters=[("ZipCensus", "Stab", ["CA"]), ("Zip Analytics", "Tier", ["High potential"])], group=[], measures=PY_ZIP + ["Orders in Census Zips"]),
]


def dax_lit(v):
    if isinstance(v, str):
        if len(v) == 10 and v[4] == "-" and v[7] == "-":
            y, m, d = v.split("-")
            return f"DATE ( {int(y)}, {int(m)}, {int(d)} )"
        return '"' + v.replace('"', '""') + '"'
    return repr(v)


def col(t, c):
    return f"'{t}'[{c}]"


def to_dax(case):
    parts = [col(t, c) for t, c in case["group"]]
    for t, c, vals in case["filters"]:
        parts.append(f"TREATAS ( {{ {', '.join(dax_lit(v) for v in vals)} }}, {col(t, c)} )")
    for m in case["measures"]:
        parts.append(f'"{m}", [{m}]')
    body = ",\n    ".join(parts)
    order = ", ".join(col(t, c) for t, c in case["group"])
    return f"// {case['id']}: {case['desc']}\nEVALUATE\nSUMMARIZECOLUMNS (\n    {body}\n)" + (f"\nORDER BY {order}" if order else "") + "\n"


def main():
    qdir = HERE / "reference" / "queries"
    qdir.mkdir(parents=True, exist_ok=True)
    for f in qdir.glob("*.dax"):
        f.unlink()
    covered = set()
    for c in CASES:
        unknown = [m for m in c["measures"] if m not in ALL]
        assert not unknown, (c["id"], unknown)
        covered.update(c["measures"])
        (qdir / f"{c['id']}.dax").write_text(to_dax(c), encoding="utf-8")
    (HERE / "queries.dax").write_text("\n".join(to_dax(c) for c in CASES), encoding="utf-8")
    print(f"{len(CASES)} cases; {len(covered)}/{len(ALL)} measures covered; missing: {sorted(set(ALL) - covered)}")
    print("measure-case pairs:", sum(len(c["measures"]) for c in CASES))


if __name__ == "__main__":
    main()
