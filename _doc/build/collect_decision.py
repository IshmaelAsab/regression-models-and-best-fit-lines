"""Content for the decision-science report for senior management (decision_content.json).

Sources: the 2x Desktop renders of every report page (img/report), cropped to individual visuals using each visual's
position in PBIR; the saved TMDL (model view diagram); the offline extracts and notebook outputs (data profiles, impact).
Run: C:\\Python\\Python312\\python.exe collect_decision.py && node build_master.js decision_content.json BestFitLine_Decision_Science_Report
"""
import hashlib
import json
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd
from matplotlib.patches import FancyBboxPatch
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
RP = ROOT / "PBIReport.Report" / "definition"
RAWD = ROOT / "_Data" / "raw"
OUT = ROOT / "_PythonNotebook" / "outputs"
IMG = HERE / "img"
VIS = IMG / "visuals"
VIS.mkdir(parents=True, exist_ok=True)
DATE = "15 November 2026"

import collect_master as CM  # noqa: E402  (reuses the TMDL parse, validation summary and hypothesis register)

blocks = []


def add(t, **kw): blocks.append({"t": t, **kw})
def h1(x): add("h1", text=x)
def h2(x): add("h2", text=x)
def h3(x): add("h3", text=x)
def p(x): add("p", text=x)
def bullets(*x): add("bullets", items=list(x))
def tbl(headers, rows, weights=None, caption=None, size=16, **kw):
    add("table", headers=headers, rows=[[str(c) for c in r] for r in rows], weights=weights or [1] * len(headers),
        caption=caption, size=size, **kw)
def callout(title, lines, color="teal"): add("callout", title=title, lines=list(lines), color=color)
def img(rel, caption, scale=1.0, max_h=None):
    im = Image.open(HERE / rel)
    add("img", path=rel.replace("\\", "/"), w=im.size[0], h=im.size[1], caption=caption, scale=scale,
        **({"max_h": max_h} if max_h else {}))


# ============================================================ visual crops
def hexid(*parts, n=20):
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:n]


PAGE_KEYS = {"p01": "Executive Summary", "p02": "Demand Rhythm", "p03": "Is the Line Real?", "p04": "Penetration Drivers",
             "p05": "Market Potential", "p06": "Price & Volume", "p07": "Fee & Stops", "p08": "Fee Scenarios",
             "p09": "Model Quality", "p10": "Zip Detail", "p11": "Glossary & Method"}


def crop(page_key, vkey, pad=6):
    """Crop one visual from the 2x render of its page, using the visual's PBIR position."""
    pid = hexid("page", page_key)
    vj = json.loads((RP / "pages" / pid / "visuals" / hexid(page_key, vkey) / "visual.json").read_text(encoding="utf-8"))
    pos = vj["position"]
    shot = Image.open(IMG / "report" / (PAGE_KEYS[page_key].replace("?", "_") + ".png")).convert("RGB")
    px = shot.load()
    xs = [x for x in range(shot.size[0]) if px[x, 20][0] > 200 and px[x, 20][1] < 40]
    x0, x1 = min(xs), max(xs) + 1
    s = (x1 - x0) / 1280.0
    box = (int(x0 + (pos["x"] - pad / 2) * s), int((pos["y"] - pad / 2) * s),
           int(x0 + (pos["x"] + pos["width"] + pad / 2) * s), int((pos["y"] + pos["height"] + pad / 2) * s))
    out = VIS / f"{page_key}_{vkey}.png"
    shot.crop(box).save(out, optimize=True)
    return f"img/visuals/{out.name}", pos["width"]


def visual(page_key, vkey, caption, shows, reading, scale=1.0):
    path, vw = crop(page_key, vkey)
    # size by native width: full width for wide visuals, at least 65% for narrow ones; never taller than ~4 inches
    img(path, caption, scale * min(1.0, max(0.65, vw / 850)), max_h=390)
    tbl(["", ""], [["What it shows", shows], ["Decision reading", reading]], [1.1, 5.4], size=15, no_header=True)


# ============================================================ model view diagram
def model_view():
    T = {t["name"]: t for t in CM.TABLES}
    lay = {  # (x, y) top-left in a 0..1 grid
        "Subscribers": (0.00, 0.98), "Fee Groups": (0.00, 0.50), "Fee Analytics": (0.00, 0.22),
        "Calendar": (0.21, 0.98), "Orders": (0.42, 0.98), "Customers": (0.63, 0.98), "Campaigns": (0.63, 0.62),
        "OrderLines": (0.42, 0.50), "Products": (0.42, 0.22), "ZipCensus": (0.21, 0.50), "Zip Analytics": (0.21, 0.16),
        "_Measures": (0.84, 0.98), "BF Results": (0.84, 0.62), "BF Test Results": (0.84, 0.40),
        "Model Coefficients": (0.63, 0.30), "Census X": (0.84, 0.18), "Census Y": (0.84, 0.07),
        "Fee Change": (0.63, 0.08), "Decile": (0.63, 0.15),
    }
    W_ = 0.155
    fig, ax = plt.subplots(figsize=(13, 9.5), dpi=170)
    ax.set_xlim(-0.01, 1.0); ax.set_ylim(-0.02, 1.0); ax.axis("off")
    geom = {}
    for n, (x, ytop) in lay.items():
        t = T[n]
        if n == "_Measures":
            cols = [f"{len(CM.MEASURES)} measures", *[f"{f}" for f in sorted({m['folder'] for m in CM.MEASURES})]]
        else:
            cols = [c["name"] for c in t["columns"] if not c.get("isHidden")][:9]
            more = len([c for c in t["columns"] if not c.get("isHidden")]) - len(cols)
            if more > 0:
                cols.append(f"+ {more} more")
        h = 0.03 + 0.019 * len(cols)
        y = ytop - h
        part = t["partitions"][0] if t["partitions"] else {"kind": "", "source": ""}
        col = "#007C92" if "PythonOutputsFolder" in part["source"] else ("#8F9293" if part["kind"] == "calculated" or n == "_Measures" else "#E60000")
        ax.add_patch(FancyBboxPatch((x, y), W_, h, boxstyle="round,pad=0.002,rounding_size=0.006", fc="white", ec="#9A9A9A", lw=0.8))
        ax.add_patch(FancyBboxPatch((x, ytop - 0.026), W_, 0.026, boxstyle="square,pad=0", fc=col, ec=col))
        ax.text(x + 0.006, ytop - 0.013, n, va="center", fontsize=7.5, color="white", weight="bold")
        for i, c in enumerate(cols):
            ax.text(x + 0.008, ytop - 0.04 - 0.019 * i, c, va="center", fontsize=6.3, color="#333333")
        geom[n] = (x, y, W_, h)
    for r in CM.RELS:
        ft, tt = r["fromColumn"].split(".")[0].strip("'"), r["toColumn"].split(".")[0].strip("'")
        (x1, y1, w1, h1_), (x2, y2, w2, h2_) = geom[ft], geom[tt]
        a = (x1 + w1 / 2, y1 + h1_ / 2); b = (x2 + w2 / 2, y2 + h2_ / 2)
        both = r["cross"] == "bothDirections"
        ax.annotate("", xy=b, xytext=a, zorder=0, arrowprops=dict(
            arrowstyle="<|-|>" if both else "-|>", color="#007C92" if both else "#6B6B6B", lw=1.0,
            ls="--" if r["isActive"] == "false" else "-", shrinkA=0, shrinkB=0,
            connectionstyle="arc3,rad=0.12" if r["isActive"] == "false" else "arc3,rad=0"))
    ax.text(0.0, -0.015, "Red = imported source table   Teal = Python result table   Grey = calculated helper / measures   "
            "Arrow = filter direction; double arrow = 1:1 both directions; dashed = inactive (used via USERELATIONSHIP)",
            fontsize=7, color="#4A4D4E")
    fig.savefig(IMG / "model_view.png", bbox_inches="tight", facecolor="white"); plt.close(fig)
    return "img/model_view.png"


# ============================================================ data previews
def preview(df, name, max_chars=22):
    df = df.copy().head(6)
    for c in df.columns:
        df[c] = df[c].map(lambda v: "" if pd.isna(v) else (str(v)[:max_chars]))
    ncol = len(df.columns)
    fig, ax = plt.subplots(figsize=(min(11, 1.25 * ncol + 0.5), 0.32 * (len(df) + 1) + 0.1), dpi=170)
    ax.axis("off")
    t = ax.table(cellText=df.values, colLabels=list(df.columns), loc="center", cellLoc="left", colLoc="left")
    t.auto_set_font_size(False); t.set_fontsize(7.5); t.scale(1, 1.25)
    for (r, c), cell in t.get_celld().items():
        cell.set_edgecolor("#D0D0D0")
        if r == 0:
            cell.set_facecolor("#E60000"); cell.set_text_props(color="white", weight="bold")
        elif r % 2 == 0:
            cell.set_facecolor("#FAFAFA")
    out = IMG / "data" / f"{name}.png"
    out.parent.mkdir(exist_ok=True)
    fig.savefig(out, bbox_inches="tight", facecolor="white", pad_inches=0.03); plt.close(fig)
    return f"img/data/{out.name}"


def tsv(name, cols=None, n=None):
    return pd.read_csv(RAWD / f"{name}.tsv", sep="\t", usecols=cols, nrows=n, dtype=str)


# ============================================================ facts
subs = pd.read_csv(RAWD / "Subscribers.tsv", sep="\t", usecols=["StartDate", "StopDate", "MonthlyFee", "Market", "Channel", "RatePlan", "IsActive"])
orders = pd.read_csv(RAWD / "Orders.tsv", sep="\t", usecols=["OrderDate", "TotalPrice", "State"])
lines = pd.read_csv(RAWD / "OrderLines.tsv", sep="\t", usecols=["NumUnits"])
prods = pd.read_csv(RAWD / "Products.tsv", sep="\t")
camps = pd.read_csv(RAWD / "Campaigns.tsv", sep="\t")
cust = pd.read_csv(RAWD / "Customers.tsv", sep="\t", usecols=["CustomerId", "HouseholdId", "Gender"])
bf = pd.read_csv(OUT / "bf_results.csv")
scen = bf[bf.result_set == "fee_scenario"].pivot_table(index="x_value", columns="series", values="value")
za = pd.read_csv(OUT / "zip_analytics.csv", dtype={"zcta5": str})
AOV = orders.TotalPrice.mean()
POT = za.potential_orders.sum()
HIGH = za[za.tier == "High potential"]
RAWM = CM.RAW
VAL = CM.VAL


def n(x): return f"{x:,.0f}"


# ============================================================ CONTENT
h1("Summary for Senior Management")
p("This report presents **The Best-Fit Line** solution as a decision tool. It shows, page by page, what the Power BI report "
  "tells management, which decision each view supports, and how far each number can be trusted. The tool turns four "
  "straight-line relationships in the organisation's own data into actions on campaign timing, market expansion, pricing "
  "and fee setting, and it tells management when a line is **not** strong enough to act on.")
tbl(["Decision", "What the evidence says", "Indicative impact", "Confidence"], [
    ["Campaign and capacity timing", "Starts peak on Thursday (1.66× Wednesday) in every year 2002–2006.", "Shift launches and staffing to Thursday–Monday.", "High (H1 supported)"],
    ["Market expansion", f"{n(POT)} potential orders below census-based expectation; {n(len(HIGH))} High-potential zips hold 69%.",
     f"≈ ${POT * AOV / 1e6:,.1f} m of orders at the ${AOV:,.0f} average order value (indicative).", "High (H3, H9 supported)"],
    ["Price policy", "$20 books: −5.7 units per $1, elasticity −0.83; interval includes zero after controls.", "Deep book discounts buy little volume; avoid them.", "Medium (H5 partly)"],
    ["Fee setting", "+2.7 points of first-year stops per $10 of fee (weighted).",
     f"+$10 on every fee: ≈ {n(scen.loc[10, 'extra_stops_wls'])} extra first-year stops, net fee revenue +${scen.loc[10, 'net_fee_revenue_wls'] / 1e6:,.0f} m a year (indicative).",
     "High (H7, H8 supported)"],
    ["Use of models", "Lines rank well (out-of-time lift 10.9×) but forecast levels poorly; a socio-economic proxy failed.", "Rank and prioritise; do not forecast from a single line.", "High (H6 supported, H2 rejected)"],
], [1.3, 2.4, 2.2, 1.2], caption="Decisions supported, evidence and indicative impact", size=15)
callout("How to use this tool", [
    "Every page answers one management question, states its answer in a headline that updates with the slicers, and shows the "
    "evidence beneath it. A decision should follow a line only if the line passes four tests used throughout: **strength** "
    "(R² and effect size), **shape** (a straight line fits), **weighting** (large groups count properly) and **validation** "
    "(it holds on data it has not seen).",
])

# ---------- 1 Solution overview ----------
h1("1. Solution Overview")
h2("1.1 The business problem")
p("Management decides every quarter when to launch campaigns, which markets to expand into, how deep to discount and how to "
  "set monthly fees. Before this solution those decisions had no quantified evidence behind them, and nothing protected "
  "them from the classic mistakes of reading a chart: a weak correlation presented as a law, a few tiny groups distorting an "
  "average, two overlapping drivers treated as separate levers, or a forecast made far outside the data.")
h2("1.2 Goal and objectives")
p("**Goal:** a trusted, board-level decision tool that quantifies the relationships behind four recurring decisions and "
  "states how much each can be trusted.")
tbl(["Objective", "Decision it serves", "Report page"], [
    ["Quantify the weekly and seasonal rhythm of customer starts", "Campaign timing; call-centre and dealer capacity", "Demand Rhythm"],
    ["Test whether socio-economic relationships are real before using them", "Choice of targeting signals", "Is the Line Real?"],
    ["Explain zip-level penetration and size the gap to potential", "Geographic expansion and target lists", "Penetration Drivers, Market Potential, Zip Detail"],
    ["Measure how volume responds to price", "Discount depth; price points by product group", "Price & Volume"],
    ["Measure how the monthly fee changes first-year stops; simulate changes", "Fee setting; retention offers", "Fee & Stops, Fee Scenarios"],
    ["Show how far each line can be trusted", "Whether to act, and how strongly", "Model Quality"],
], [2.6, 2.2, 1.7], caption="Objectives and the decisions they serve", size=15)
h2("1.3 Hypotheses")
p("Each hypothesis was written with a pass/fail rule before any analysis, so the answer could not be bent to fit the data.")
tbl(["ID", "Hypothesis", "Verdict", "What it means for management"], [
    [t["id"], t["hypothesis"], t["verdict"], {
        "H1": "Demand has a reliable weekly rhythm to plan around.",
        "H2": "This census proxy is not a usable targeting signal.",
        "H3": "Affluent zips buy more; expected demand can be set per zip.",
        "H4": "Income and education are one signal, not two levers.",
        "H5": "Price cuts on books buy little, uncertain volume.",
        "H6": "Even a weak line can rank months for planning.",
        "H7": "Higher fees cost first-year customers; weighting matters.",
        "H8": "The fee effect is real after market, channel and plan.",
        "H9": "Under-penetration is concentrated and targetable.",
    }[t["id"]]] for t in CM.TESTS], [0.35, 2.6, 0.9, 2.4], caption="Hypotheses and verdicts", size=15)

# ---------- 2 Review ----------
h1("2. Review: Context and Practical Relevance")
p("A best-fit line is the most widely used — and most widely misused — tool in business analytics. It is easy to draw on "
  "any chart, easy to explain, and it produces a single slope that sounds like a lever: 'each extra $10 of fee costs 2.7 "
  "points of retention'. That simplicity is its value and its risk.")
tbl(["Practical lesson", "Why it matters for decisions", "Where the report shows it"], [
    ["A significant slope can still be useless", "With tens of thousands of zips, almost any slope is 'significant'; what matters is how much the line explains and whether it holds.", "Is the Line Real? (R² 0.026, t −29.5)"],
    ["Weight by size", "Treating a fee taken by one customer like a fee taken by 400,000 hides the real relationship.", "Fee & Stops (R² 0.001 unweighted vs 0.33 weighted)"],
    ["Overlapping drivers are one signal", "Income and education move together; funding them as separate levers double-counts.", "Penetration Drivers"],
    ["Check the shape", "A line through a curve averages different regimes; deciles and smoothers show the real shape.", "Is the Line Real? (decile chart)"],
    ["Rank, don't forecast", "A low-R² line can still order months or zips well, but its level forecasts are poor.", "Model Quality (lift 10.9×, MAPE high)"],
    ["Stay inside the data", "Lines and scenarios are valid only where data exists.", "Fee Scenarios (extrapolation guard)"],
], [1.6, 3.2, 1.8], caption="Practical lessons built into the tool", size=15)
p("The methods follow the reference chapter 'The Best-Fit Line' (twelve SQL code patterns covering moving averages, "
  "least-squares by sufficient statistics, price-volume lines, decile comparisons, weighted regression and penetration "
  "modelling) and extend it with standard statistical practice: weighted and count regressions, robust errors, "
  "cross-validation, out-of-time testing and spatial clustering tests.")

# ---------- 3 Methodology ----------
h1("3. Methodology")
h2("3.1 Techniques applied")
tbl(["Decision area", "Technique", "Why this technique", "Decision rule"], [
    ["Demand timing", "Moving averages; weekday index; negative-binomial count model", "Counts per day need a count model; moving averages remove weekday noise", "Weekday explains ≥ 10% of variation and peak/trough ≥ 1.2"],
    ["Signal discipline", "OLS with R², Spearman, deciles and smoother; replication in 50 states", "Separates strength, shape and generality of a relationship", "|r| ≥ 0.30 and R² ≥ 0.10"],
    ["Market potential", "Multiple regression with standardised effects, VIF and cross-validation; Poisson scoring; Moran's I", "Fair comparison of drivers; never-negative expected orders; tests clustering", "Both effects positive, R² ≥ 0.20, CV within 0.05; Moran's I > 0"],
    ["Price", "Monthly price-volume line; log-log elasticity with robust (HAC) errors and controls", "Elasticity is comparable across products; controls separate promotions and season", "Slope < 0 with interval excluding 0"],
    ["Fee and retention", "Weighted least squares; Wilson intervals; empirical Bayes; logistic model tested out of time; scenario", "Weights give large fee groups their proper vote; the logistic model adds controls", "Weighted slope > 0 (CI excludes 0) and fee effect survives controls"],
    ["Trust", "Decile lift in and out of time; residual diagnostics; DAX re-implemented in Python", "Shows whether a line ranks well and proves the report numbers", f"Lift ≥ 1.5× and Spearman ≥ 0.30; {VAL['cells']:,} of {VAL['cells']:,} cells reconcile"],
], [1.1, 2.0, 2.0, 1.6], caption="Techniques and decision rules", size=14)
h2("3.2 The semantic model — the decision engine")
p(f"The Power BI semantic model holds the governed numbers behind every page: {len(CM.TABLES)} tables, {len(CM.RELS)} "
  f"relationships and {len(CM.MEASURES)} measures organised in numbered folders (base counts, narrative headlines, demand, "
  "relationships, penetration, price, fee and retention, model quality, scenario, helpers and Python results). Fitted lines "
  "are computed live in DAX for whatever the user selects, so the report re-fits a line for a state, a product group or "
  "a market in a click; results that need heavier statistics come from the Python notebooks through one folder parameter.")
img(model_view(), "Semantic model (model view generated from the saved TMDL)")
tbl(["Design choice", "Why it matters to the decision-maker"], [
    ["Subscribers, Orders and census zips are linked through the Calendar and ZipCensus tables", "Every slicer (year, state, market, channel) changes every number on a page consistently."],
    ["Zip Analytics and Fee Analytics are linked 1:1 in both directions to ZipCensus and Fee Groups", "Selecting a target tier or fee band filters the live sales and subscriber measures, not just the Python scores."],
    ["Notebook results (BF Results, coefficients, verdicts) are kept separate and filtered per visual", "Python evidence sits beside live measures without double counting."],
    ["Helper tables for the census variable selectors, fee change and deciles", "Lets a manager re-run the analysis (choose X and Y, choose a fee change) without code."],
    [f"Every measure re-computed independently in Python ({VAL['cells']:,} cells, {VAL['failed']} failures)", "The numbers on the board report are proven, not assumed."],
], [3, 3.5], caption="Model design choices and their value", size=15)

h2("3.3 About the data")
p("The model imports its source tables from the organisation's SQL Server database (a snapshot held in the model); the "
  "analysis and validation use offline extracts of the same tables, reconciled by row counts and totals. Personal fields "
  "(such as first names) are not shown in this report.")
DATA = [
    ("Subscribers", "One row per subscription: rate plan, monthly fee, market, channel, start and stop dates, tenure.",
     f"{n(len(subs))} subscriptions starting {subs.StartDate.dropna().min()} to {subs.StartDate.dropna().max()}; "
     f"{subs.IsActive.mean():.0%} active at the cut-off; median fee ${subs.MonthlyFee.median():.0f}; markets "
     + ", ".join(f"{k} {v / len(subs):.0%}" for k, v in subs.Market.value_counts().items()) + ".",
     "Demand Rhythm (daily starts), Fee & Stops and Fee Scenarios (2004–2005 cohort of 2.41 m).",
     "Data ends 28 Dec 2006, so the first-year window uses 2004–2005 starts; 181 rows lack a start date.",
     tsv("Subscribers", ["SubscriberId", "RatePlan", "MonthlyFee", "Market", "Channel", "StartDate", "StopDate", "StopType", "Tenure"], 6)),
    ("Orders", "One row per order: customer, campaign, date, city, state, zip, payment type, totals.",
     f"{n(len(orders))} orders from {orders.OrderDate.min()} to {orders.OrderDate.max()}; average order ${AOV:,.2f} "
     f"(median ${orders.TotalPrice.median():.2f}); {orders.State.nunique()} state codes.",
     "Penetration Drivers, Market Potential, Zip Detail (orders per household by zip).",
     "3.4% of orders have a zip with no census match and are excluded from penetration.",
     tsv("Orders", ["OrderId", "CampaignId", "OrderDate", "State", "ZipCode", "PaymentType", "TotalPrice", "NumUnits"], 6)),
    ("OrderLines and Products", "Order lines (product, unit price, units) and the product catalogue (group, full price, stock flag).",
     f"{n(len(lines))} order lines and {n(lines.NumUnits.sum())} units; {n(len(prods))} products in "
     f"{prods.GroupName.nunique()} groups (" + ", ".join(f"{k} {v}" for k, v in prods.GroupName.value_counts().head(4).items()) + ", …).",
     "Price & Volume and Model Quality (monthly price and units, e.g. books at $20 full price).",
     "Realised price varies through promotions and product mix, so the price line is not a pure demand curve.",
     tsv("OrderLines", ["OrderLineId", "OrderId", "ProductId", "BillDate", "UnitPrice", "NumUnits", "TotalPrice"], 6)),
    ("ZipCensus", "Census profile per zip code (ZCTA): households, income, education, public assistance, age, home values and more.",
     f"{n(int(RAWM['ZipCensus']['rows']))} zips; the model keeps 25 of {RAWM['ZipCensus']['columns']} columns.",
     "Is the Line Real?, Penetration Drivers, Market Potential, Zip Detail.",
     "Survey estimates: small zips are noisy; relationships are associations, not causes.",
     tsv("ZipCensus", ["zcta5", "Stab", "County", "TotHHs", "MedianHHInc", "pctBachelorsormore", "pctNumHHPubAssist", "MedianAge"], 6)),
    ("Calendar, Campaigns and Customers", "Calendar with weekday and holiday flags; campaign catalogue (channel, discount); customers and households.",
     f"Calendar {n(int(RAWM['Calendar']['rows']))} days; {len(camps)} campaigns (" + ", ".join(f"{k} {v}" for k, v in camps.Channel.value_counts().head(4).items())
     + f", …); {n(len(cust))} customers in {n(cust.HouseholdId.nunique())} households.",
     "Time intelligence on every page; campaign discount as a price control; customer counts.",
     "Customers' gender is blank for 9% of rows (shown as blank, not as a category).",
     tsv("Campaigns", ["CampaignId", "CampaignName", "Channel", "Discount", "FreeShppingFlag"], 6)),
    ("Python result tables", "Zip scores (expected and potential orders, tier), fee-group results (shrunk stop rates, bands), notebook "
     "results for charts, model coefficients and the hypothesis register.",
     ", ".join(f"{m['file']} {int(m['rows']):,} rows" for m in CM.OUT_MAN if m["file"] != "data_dictionary.csv") + ".",
     "Market Potential, Fee & Stops, every 'notebook' visual and the Executive Summary verdict table.",
     "Produced by nine reproducible notebooks with a checksummed manifest; refreshed when the notebooks are re-run.",
     pd.read_csv(OUT / "zip_analytics.csv", dtype={"zcta5": str}, usecols=["zcta5", "state", "households", "orders_all_time", "expected_orders", "potential_orders", "potential_rank", "tier"]).sort_values("potential_rank").head(6).round({"expected_orders": 1, "potential_orders": 1}).astype({"potential_rank": int})),
]
for name, what, size_, used, caveat, df in DATA:
    h3(name)
    tbl(["", ""], [["What it is", what], ["Size and coverage", size_], ["Used for", used], ["Quality note", caveat]],
        [1.2, 5.3], size=15, no_header=True)
    img(preview(df, re.sub(r"\W+", "_", name).lower()), f"Data preview — {name}", 0.95)

# ---------- 4 Analysis & insights ----------
h1("4. Analysis & Insights: Report Walkthrough")
p("Each section starts with the decision the page supports, then walks through every chart at full width. All views show the "
  "default selection; slicers re-compute every live number, headline and fitted line for any year, market, channel, state, "
  "product group, tier or fee band.")

PAGES = [
    ("p01", "Decision: where to focus management attention first.", "Executive Summary", [
        ("kpis", "Headline KPIs", "Hypotheses supported, first-year stop rate, the weighted fee effect, orders per household, book price elasticity and the order gap.", "Seven of nine relationships pass their rules; the two largest levers are the fee (+2.7 points per $10) and the 64K-order market gap."),
        ("verdicts", "Hypothesis register", "Every hypothesis with its verdict, coloured teal (supported), amber (partly) or red (rejected).", "Act on the teal rows; treat H5 (price) with caution and do not use the H2 proxy."),
        ("dow", "Starts by weekday", "Average starts per weekday relative to an average day, busiest first.", "Thursday to Sunday carry the demand; Wednesday runs a third below average."),
        ("feeband", "First-year stop rate by fee band", "Share of 2004–2005 starters who stopped within a year, by fee band.", "Stops rise from 16% for fees up to $25 to 40% above $60: fee level is a retention lever."),
        ("tier", "Potential orders by target tier", "Expected minus actual orders summed by target tier.", "The High-potential tier holds most of the gap: concentrate expansion there."),
    ]),
    ("p02", "Decision: when to launch campaigns and staff channels.", "Demand Rhythm", [
        ("kpis", "Demand KPIs", "Starts, starts per day, days in the window, stops and active customers for the selection.", "Use the Year, Market and Channel slicers to size demand for a planning scenario."),
        ("daily", "Daily starts with moving averages", "2004 daily starts (grey) with 7- and 28-day moving averages.", "The weekday saw-tooth hides a steady upward trend; plan on the moving average, not single days."),
        ("dowidx", "Weekday index", "Starts per weekday relative to an average day, for the selection.", "Thursday 1.09 vs Wednesday 0.66: a 1.66× swing between best and worst day."),
        ("byyear", "Weekday index by year", "The same index for each year 2002–2006 (notebook 03).", "The Wednesday dip repeats every year: the rhythm is structural, safe to plan on."),
        ("rr", "Rate ratios vs Monday", "Expected starts relative to Monday from the negative-binomial model, 2004.", "Wednesday has 41% fewer starts than Monday after accounting for month and holidays."),
    ]),
    ("p03", "Decision: whether a socio-economic signal is safe to use for targeting.", "Is the Line Real?", [
        ("kpis", "Fit statistics", "Zips, R², correlation, slope and t-statistic for the chosen X, Y and state.", "A t-statistic of −29.5 with R² 0.026: statistically significant, practically useless."),
        ("scatter", "Scatter with best-fit line", "Every zip with the OLS line for the chosen census pair.", "Points scatter widely around a flat line: the variable does not predict the other."),
        ("deciles", "Minnesota by education decile", "Median public-assistance share in each education decile (notebook 04).", "Flat across deciles: there is no shape to exploit, straight or curved."),
        ("states", "R² by state", "R² of the same line fitted state by state.", "Only 8 of 50 states reach R² 0.10: the relationship does not generalise."),
    ]),
    ("p04", "Decision: which zip characteristics define expected demand.", "Penetration Drivers", [
        ("kpis", "Penetration KPIs", "Orders per household and single-driver R² for income, education and public assistance.", "Education (0.27) and income (0.25) each explain about a quarter of penetration."),
        ("scatter", "Penetration against the selected driver", "Zips with 1,000+ households; red line is the fitted trend.", "Penetration rises steadily with education: affluent, educated zips buy more."),
        ("betas", "Standardised effects", "Effect of a one-standard-deviation change in each driver (three-driver model).", "Education has the largest effect, income next; public assistance is small."),
        ("models", "Cross-validated R² by model", "Out-of-sample fit of alternative penetration models.", "Richer 13-variable models reach a cross-validated R² of about 0.47–0.49; the two-driver line already captures most of the signal."),
        ("coef", "Model coefficients", "Standardised coefficients from the notebook models.", "Adding income to education changes little: treat them as one affluence signal."),
    ]),
    ("p05", "Decision: which markets to expand into first.", "Market Potential", [
        ("kpis", "Market KPIs", "Potential, expected and actual orders, actual vs expected, High-potential zips and share of the national gap.", "Nationally, actual equals expected (100%), but 64K orders sit in zips that under-perform."),
        ("state", "Potential orders by state", "States ranked by their order gap.", "California dominates; Texas, Illinois, Virginia and New York follow."),
        ("targets", "Target list", "Zips ranked by potential orders, with expected, actual and actual-vs-expected.", "A ready target list: the top zips are metro areas where we sell well below expectation."),
        ("tiers", "Potential by tier", "Gap by target tier.", "The High tier (top 10% of zips) holds 69% of the gap: focus is efficient."),
        ("stscatter", "States: actual vs expected", "Each state's actual against expected orders; bubble size = potential.", "States below the diagonal under-perform their census profile; California is furthest below."),
    ]),
    ("p06", "Decision: how deep to discount and how to set price points.", "Price & Volume", [
        ("kpis", "Price KPIs", "Months, slope, R², elasticity and average price for the selected products; $20 book elasticity.", "Across all products the line is meaningless (R² 0.002); price policy must be set per product group."),
        ("units", "$20 books: actual vs expected units", "Monthly units against the price line's expectation (notebook 06).", "The line tracks the pattern only loosely: other factors drive most months."),
        ("price", "$20 books: realised price", "Average realised price per month.", "Realised price rose from about $10 to $19 in late 2010 without a matching fall in units."),
        ("elastic", "Elasticity by product group", "Live log-log elasticity by product group.", "Apparel is price-sensitive (−1.8); books (−0.3) are not: discount apparel, not books."),
        ("models", "Three $20 book price models", "Estimates with 95% intervals and p-values for linear, log-log and controlled models.", "Once trend, season and discount are controlled, the interval includes zero: the volume gain from cutting price is uncertain."),
    ]),
    ("p07", "Decision: how to set monthly fees with retention in mind.", "Fee & Stops", [
        ("kpis", "Fee KPIs", "Cohort size, first-year stop rate, weighted fee effect, weighted vs unweighted R², fee groups.", "Weighted R² 0.33 vs unweighted 0.001: the same data gives opposite answers unless groups are weighted."),
        ("bubble", "Stop rate by fee (bubbles = subscribers)", "Each fee group, sized by subscribers; grey dashed line is the unweighted trend.", "Tiny groups at 0% or 100% stop rates pull the unweighted line flat; the big bubbles rise with fee."),
        ("lines", "Weighted vs unweighted line", "Fitted stop rate by fee: weighted (red), unweighted (grey), shrunk observed rates (teal).", "The weighted line follows the large fee groups: +2.7 points per $10."),
        ("feeband", "Stop rate by fee band", "First-year stop rate per fee band; tooltip gives the 95% interval.", "A clear staircase: 16% → 21% → 33% → 32% → 40%."),
        ("odds", "Odds ratios", "Subscriber-level logistic model with market, channel and rate plan.", "Each $10 of fee raises the odds of a first-year stop by 20%, even after controls."),
    ]),
    ("p08", "Decision: whether and how much to change the monthly fee.", "Fee Scenarios", [
        ("kpis", "Scenario KPIs", "New average fee, expected stop rate, extra stops, revenue at risk and net fee revenue for the selected change.", "Select a change to see its retention cost and revenue effect before deciding."),
        ("extra", "Extra first-year stops by fee change", "Two models: weighted line (red) and logistic model (grey).", f"+$10 means about {n(scen.loc[10, 'extra_stops_logit_2005'])}–{n(scen.loc[10, 'extra_stops_wls'])} extra first-year stops; the models agree on direction and size."),
        ("net", "Net annual fee revenue change", "Fee revenue gained from the higher fee less revenue lost from extra stops.", f"+$10 still raises first-year fee revenue (≈ +${scen.loc[10, 'net_fee_revenue_wls'] / 1e6:,.0f} m), but at the cost of ≈ {n(scen.loc[10, 'extra_stops_wls'])} customers and their later lifetime value."),
        ("rate", "Expected stop rate by fee change", "Weighted-line stop rate across the ±$20 range.", "Each $1 of fee adds about 0.27 points of first-year stops."),
        ("guard", "Extrapolation guard", "Lowest and highest observed fees (100+ subscribers), the scenario fee and an in-range flag.", "All ±$20 scenarios stay inside the observed $10–$300 range: the line is not being stretched."),
    ]),
    ("p09", "Decision: how much weight to put on each line.", "Model Quality", [
        ("kpis", "Model-quality KPIs ($20 books)", "Lift, R², RMSE, MAE and MAPE of the price line.", "Lift 11.5× with R² 0.11: excellent ranking, poor level accuracy."),
        ("decile", "Actual vs expected by decile", "Months ranked by the line's prediction, in ten groups.", "Top-predicted months really are the strongest: the line ranks well."),
        ("oot", "Out-of-time lift", "The earlier line scoring later months it never saw.", "Ranking holds out of time (10.9×), but predicted levels exceed actuals: do not forecast with it."),
        ("score", "Scorecard", "In-sample vs out-of-sample fit for every model.", "Out-of-sample fit is reported wherever a holdout exists; the census line is weak in every view."),
        ("diag", "Assumption diagnostics", "Tests of constant variance, normality and influence.", "Several models fail equal-variance tests, which is why robust or weighted methods were used."),
    ]),
    ("p10", "Decision: what to do in one specific market.", "Zip Detail", [
        ("profile", "Census profile", "Households, income, education, public assistance and age for the zip (drill-through).", "Gives regional teams the profile behind the zip's expected demand."),
        ("kpis", "Zip KPIs", "Orders per 1,000 households, expected, actual and potential orders, revenue.", "Shows how far the zip is from its potential (shown here for all zips)."),
        ("ave", "Actual vs expected orders", "Actual against model-expected orders for the selected zip.", "A large gap marks a zip for local marketing or channel investment."),
    ]),
]
for i, (pk, decision, title, vis) in enumerate(PAGES, 1):
    h2(f"4.{i} {title}")
    callout(decision, [{
        "p01": "Start here: the verdicts tell management which relationships are strong enough to act on.",
        "p02": "Trigger: plan launches and staffing on the moving average and the weekday index, not on single days.",
        "p03": "Rule: use a variable for targeting only if R² ≥ 0.10, the shape is consistent and it holds across states.",
        "p04": "Rule: build expected demand from one affluence profile; do not fund income and education separately.",
        "p05": "Trigger: prioritise High-potential zips with the largest gap; review actual vs expected quarterly.",
        "p06": "Rule: discount only where elasticity is below −1 and its interval excludes zero.",
        "p07": "Rule: any fee change must be priced with its expected first-year stops made explicit.",
        "p08": "Trigger: accept a fee change only if the revenue gain outweighs the customers lost, within the observed range.",
        "p09": "Rule: use lines to rank and prioritise; require out-of-time evidence before acting.",
        "p10": "Use: one-page brief for a target market, reached by right-clicking a zip on Market Potential.",
    }[pk]])
    for vkey, cap, shows, reading in vis:
        visual(pk, vkey, f"{title} — {cap}", shows, reading)

# ---------- 5 Findings & conclusion ----------
h1("5. Findings & Conclusion")
h2("5.1 Key findings")
tbl(["Finding", "Evidence", "Business impact"], [
    ["Demand has a stable weekly rhythm", "Weekday explains 18% of daily variation; Thursday 1.66× Wednesday; same pattern 2002–2006", "Re-timing launches and capacity to Thursday–Monday captures more starts per campaign day at no extra cost."],
    ["Socio-economic proxies must be tested", "Education vs public assistance: R² 0.005 in Minnesota, 8 of 50 states reach 0.10", "Avoids spending on targeting signals that do not work."],
    ["Affluence defines expected demand", "Education and income: β 0.33 and 0.26, R² 0.30, overlap VIF 2.1", "A single affluence profile sets realistic expected orders for every zip."],
    ["The market gap is concentrated", f"{n(POT)} potential orders; High tier {n(len(HIGH))} zips hold 69%; California 32%; Moran's I 0.41",
     f"≈ ${POT * AOV / 1e6:,.1f} m of orders (at ${AOV:,.0f} per order) is addressable, most of it in a short list of zips."],
    ["Book discounts buy little volume", "Elasticity −0.83; interval includes zero after controls; apparel −1.8", "Protects margin: discount apparel selectively, keep book discounts shallow."],
    ["Fee drives first-year stops", "+2.7 points per $10 weighted (R² 0.33); odds ratio 1.20 per $10 after controls",
     f"+$10 on fees ≈ {n(scen.loc[10, 'extra_stops_wls'])} extra first-year stops a cohort; −$10 retains a similar number at ≈ ${-scen.loc[-10, 'net_fee_revenue_wls'] / 1e6:,.0f} m of fee revenue."],
    ["Lines rank better than they forecast", "Out-of-time lift 10.9×, Spearman 0.61; levels over-predicted", "Use the tool to prioritise (zips, months, fee groups), not to set volume targets."],
], [1.6, 2.4, 2.6], caption="Findings and expected business impact", size=15)
h2("5.2 Strategic decisions this tool informs")
tbl(["Decision", "Recommended action", "Owner", "Monitor on page"], [
    ["Campaign calendar", "Launch Thursday–Monday; avoid Wednesday launches; staff to the weekday index", "Marketing, Operations", "Demand Rhythm"],
    ["Expansion plan", "Pilot in California High-potential zips, then roll out by state rank", "Sales, Marketing", "Market Potential, Zip Detail"],
    ["Targeting signals", "Use the affluence profile; drop untested proxies", "Analytics", "Penetration Drivers, Is the Line Real?"],
    ["Discount policy", "Shallow book discounts; test apparel promotions with a control group", "Pricing", "Price & Volume"],
    ["Fee review", "Model every fee change in the scenario planner; pair increases with retention offers for high-fee segments", "Finance, Product, Retention", "Fee Scenarios, Fee & Stops"],
    ["Analytical governance", "Act on a line only after the four tests; refresh and re-validate after every data load", "Analytics", "Model Quality"],
], [1.3, 3, 1.2, 1.5], caption="Decisions, actions and ownership", size=15)
h2("5.3 Conditions and limits")
bullets("All relationships are associations from historical data; large changes (for example a fee rise) should be piloted with a control group.",
        "Impact figures are indicative: they hold other factors constant and stay inside the observed data range.",
        "Subscriber data ends in December 2006 and order data in September 2016; refresh before using the tool for a new plan.",
        "The fee scenario counts first-year effects only; customers lost also take their later lifetime value with them.")
callout("Conclusion", [
    "The tool gives management evidence-based answers to four recurring decisions and, as importantly, tells them when the evidence "
    "is too weak to act on. The largest opportunities are a concentrated market gap that can be targeted zip by zip and a fee "
    "policy that is currently set without its retention cost in view. Both can be acted on now; price policy should be tested first.",
], color="red")

content = {"meta": {"version": "1.0", "date": DATE, "kicker": "DECISION-SCIENCE REPORT", "header": "Decision-Science Report",
                    "subtitle": "How the Power BI tool informs campaign timing, market expansion, pricing and fee decisions",
                    "cover_rows": [
                        ["Document", "Decision-science report for senior management"],
                        ["Version", f"1.0  —  {DATE}"],
                        ["Audience", "Executive leadership; marketing, sales, pricing, finance and retention owners"],
                        ["Evidence base", f"Power BI report ({len(PAGES) + 1} pages) on a validated model; nine Python notebooks; {VAL['cells']:,} of {VAL['cells']:,} measure cells reconciled"],
                        ["Companions", "BestFitLine_Solution_Documentation (technical); BestFitLine_Solution_Plan (living plan)"],
                    ]}, "blocks": blocks}
(HERE / "decision_content.json").write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"{len(blocks)} blocks, {sum(b['t'] == 'img' for b in blocks)} images ({len(list(VIS.glob('*.png')))} visual crops)")
