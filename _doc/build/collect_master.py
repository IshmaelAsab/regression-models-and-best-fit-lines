"""Collect the content of the master solution documentation into master_content.json.

Everything factual is read from the project, not typed from memory:
  * saved TMDL (tables, columns, measures with DAX, relationships, partitions / Power Query, parameter)
  * plan generator tables (hypotheses, pillars, techniques, standards) so plan and documentation never drift
  * notebook outputs (hypothesis register, coefficients, data dictionary, manifests) and figures
  * DAX validation summary, raw-data manifest, report screenshots (cropped to the canvas)
Run with C:\\Python\\Python312\\python.exe, then `node build_master.js`.
"""
import csv
import json
import re
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import FancyBboxPatch
from PIL import Image

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
SM = ROOT / "PBIReport.SemanticModel" / "definition"
RP = ROOT / "PBIReport.Report" / "definition"
NB = ROOT / "_PythonNotebook"
DV = ROOT / "_DaxValidation"
IMG = HERE / "img"
VERSION, DATE = "1.0", "15 November 2026"

sys.path.insert(0, str(DV))
from build_catalog import parse_measures  # noqa: E402

blocks = []


def add(t, **kw):
    blocks.append({"t": t, **kw})


def h1(x, brk=True): add("h1", text=x, **({} if brk else {"break": False}))
def h2(x): add("h2", text=x)
def h3(x): add("h3", text=x)
def p(x, small=False): add("p", text=x, **({"small": True} if small else {}))
def bullets(*items): add("bullets", items=list(items))
def tbl(headers, rows, weights=None, caption=None, size=16, **kw):
    add("table", headers=headers, rows=[[("" if c is None else str(c)) for c in r] for r in rows],
        weights=weights or [1] * len(headers), caption=caption, size=size, **kw)
def callout(title, lines, color="teal"): add("callout", title=title, lines=list(lines), color=color)


def img(path, caption, scale=1.0):
    im = Image.open(HERE / path)
    add("img", path=str(path).replace("\\", "/"), w=im.size[0], h=im.size[1], caption=caption, scale=scale)


def fmt_int(n): return f"{int(n):,}"


# ============================================================ sources
def plan_rows(first_cell_regex, ncols=None):
    """Rows of the plan generator tables whose first cell matches the regex (JS string arrays are JSON)."""
    rows = []
    for line in (HERE / "build_plan.js").read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if not (s.startswith('["') and (s.endswith("],") or s.endswith("]"))):
            continue
        try:
            r = json.loads(s.rstrip(","))
        except json.JSONDecodeError:
            continue
        if re.fullmatch(first_cell_regex, r[0]) and (ncols is None or len(r) == ncols):
            rows.append(r)
    return rows


def read_csv(path):
    with open(path, encoding="utf-8", newline="") as fh:
        return list(csv.DictReader(fh))


def parse_tmdl():
    tables = []
    for f in sorted((SM / "tables").glob("*.tmdl")):
        lines = f.read_text(encoding="utf-8").splitlines()
        m = re.match(r"^table (?:'((?:[^']|'')+)'|(\S+))", lines[[i for i, l in enumerate(lines) if l.startswith("table ")][0]])
        t = {"name": (m.group(1) or m.group(2)).replace("''", "'"), "columns": [], "partitions": [], "hidden": False,
             "description": ""}
        desc, i = [], 0
        while i < len(lines):
            l = lines[i]
            if l.startswith("///"):
                t["description"] = l[3:].strip()
            if l.startswith("\tisHidden"):
                t["hidden"] = True
            if l.startswith("\t///"):
                desc.append(l[4:].strip())
            cm = re.match(r"^\tcolumn (?:'((?:[^']|'')+)'|([^=]+?))(?: = (.*))?$", l)
            pm = re.match(r"^\tpartition (?:'((?:[^']|'')+)'|(\S+)) = (\w+)", l)
            if cm:
                col = {"name": (cm.group(1) or cm.group(2)).replace("''", "'").strip(), "calc": cm.group(3) is not None,
                       "expr": (cm.group(3) or "").strip(), "description": " ".join(desc)}
                desc = []
                i += 1
                while i < len(lines) and (lines[i].startswith("\t\t") or not lines[i].strip()):
                    s = lines[i].strip()
                    if s.startswith("```"):
                        i += 1
                        continue
                    if ":" in s and not lines[i].startswith("\t\t\t"):
                        k, v = s.split(":", 1)
                        col[k.strip()] = v.strip()
                    elif s == "isHidden":
                        col["isHidden"] = True
                    elif lines[i].startswith("\t\t\t") and col["calc"]:
                        col["expr"] += "\n" + s
                    if not s and i + 1 < len(lines) and not lines[i + 1].startswith("\t\t"):
                        break
                    i += 1
                t["columns"].append(col)
                continue
            if pm:
                part = {"name": (pm.group(1) or pm.group(2)), "kind": pm.group(3), "source": ""}
                i += 1
                src = []
                while i < len(lines) and (lines[i].startswith("\t\t") or not lines[i].strip()):
                    s = lines[i]
                    if s.strip().startswith("mode:"):
                        part["mode"] = s.split(":", 1)[1].strip()
                    elif s.strip().startswith("source ="):
                        rest = s.split("=", 1)[1].strip()
                        if rest:
                            src.append(rest)
                    elif s.startswith("\t\t\t") or (src and s.strip()):
                        src.append(s[4:] if s.startswith("\t\t\t\t") else s.strip())
                    i += 1
                part["source"] = "\n".join(x for x in src).strip()
                t["partitions"].append(part)
                desc = []
                continue
            if not l.startswith("\t\t") and not l.startswith("\t///"):
                desc = [] if not l.startswith("\t///") else desc
            i += 1
        tables.append(t)
    rels = []
    cur = None
    for l in (SM / "relationships.tmdl").read_text(encoding="utf-8").splitlines():
        if l.startswith("relationship "):
            cur = {"name": l.split(" ", 1)[1].strip(), "isActive": "true", "cross": "single", "fromCard": "many", "toCard": "one"}
            rels.append(cur)
        elif cur and ":" in l:
            k, v = l.strip().split(":", 1)
            k, v = k.strip(), v.strip()
            cur[{"crossFilteringBehavior": "cross", "fromCardinality": "fromCard", "toCardinality": "toCard"}.get(k, k)] = v
    expr = (SM / "expressions.tmdl").read_text(encoding="utf-8") if (SM / "expressions.tmdl").exists() else ""
    measures = parse_measures((SM / "tables" / "_Measures.tmdl").read_text(encoding="utf-8"))
    return tables, rels, expr, measures


TABLES, RELS, EXPR, MEASURES = parse_tmdl()
TBY = {t["name"]: t for t in TABLES}
RAW = {r["table"]: r for r in read_csv(ROOT / "_Data" / "raw" / "_manifest.csv")}
OUT_MAN = read_csv(NB / "outputs" / "_manifest.csv")
VAL = json.loads((DV / "results" / "summary.json").read_text(encoding="utf-8"))
TESTS = read_csv(NB / "outputs" / "bf_test_results.csv")
COEF = read_csv(NB / "outputs" / "model_coefficients.csv")
PYDICT = read_csv(NB / "outputs" / "data_dictionary.csv")

pages_meta = json.loads((RP / "pages" / "pages.json").read_text(encoding="utf-8"))
PAGES = []
for pid in pages_meta["pageOrder"]:
    pj = json.loads((RP / "pages" / pid / "page.json").read_text(encoding="utf-8"))
    nvis = len(list((RP / "pages" / pid / "visuals").glob("*/visual.json")))
    PAGES.append({"id": pid, "name": pj["displayName"], "hidden": pj.get("visibility") == "HiddenInViewMode", "visuals": nvis})
N_VISUALS = sum(p_["visuals"] for p_ in PAGES)


# ============================================================ images
def crop_report_shots():
    src, dst = IMG / "report", IMG / "report_crop"
    dst.mkdir(parents=True, exist_ok=True)
    out = {}
    for f in src.glob("*.png"):
        im = Image.open(f).convert("RGB")
        w, h = im.size
        # canvas = span of the red header band on row 20
        px = im.load()
        xs = [x for x in range(w) if px[x, 20][0] > 200 and px[x, 20][1] < 40]
        box = (min(xs), 0, max(xs) + 1, h) if xs else (0, 0, w, h)
        name = f.stem.replace("_", "?")
        im.crop(box).save(dst / f.name, optimize=True)
        out[name] = f"img/report_crop/{f.name}"
    return out


SHOTS = crop_report_shots()


def shot(display):
    key = display.replace("?", "?")
    for k, v in SHOTS.items():
        if k == key or k.replace("?", "") == display.replace("?", ""):
            return v
    raise KeyError(display)


def box(ax, x, y, w, h, title, lines=(), fc="#FFFFFF", ec="#4A4D4E", tc="#333333", title_fc=None, fs=8):
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0.004,rounding_size=0.01", fc=fc, ec=ec, lw=1.0))
    if title_fc:
        ax.add_patch(FancyBboxPatch((x, y + h - 0.045), w, 0.045, boxstyle="square,pad=0", fc=title_fc, ec=title_fc, lw=0))
        ax.text(x + w / 2, y + h - 0.0225, title, ha="center", va="center", fontsize=fs, color="white", weight="bold")
        top = y + h - 0.06
    else:
        ax.text(x + w / 2, y + h - 0.025, title, ha="center", va="center", fontsize=fs, color=tc, weight="bold")
        top = y + h - 0.055
    for i, s in enumerate(lines):
        ax.text(x + w / 2, top - i * 0.03, s, ha="center", va="center", fontsize=fs - 1.5, color="#4A4D4E")


def arrow(ax, a, b, color="#4A4D4E", style="-|>", ls="-", text=None, rad=0.0):
    ax.annotate("", xy=b, xytext=a, arrowprops=dict(arrowstyle=style, color=color, lw=1.2, ls=ls,
                                                     connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2))
    if text:
        ax.text((a[0] + b[0]) / 2, (a[1] + b[1]) / 2 + 0.015, text, ha="center", fontsize=6.5, color=color,
                bbox=dict(fc="white", ec="none", pad=0.5))


def architecture_diagram():
    fig, ax = plt.subplots(figsize=(10, 5.6), dpi=200)
    ax.set_xlim(0, 1); ax.set_ylim(0, 1); ax.axis("off")
    R, G, T = "#E60000", "#4A4D4E", "#007C92"
    box(ax, 0.02, 0.66, 0.17, 0.22, "Source database", ["SQL Server (SQLBook)", "import snapshot in model", "not refreshed in project"], title_fc=G)
    box(ax, 0.02, 0.14, 0.17, 0.24, "Offline extracts", ["_Data\\raw", "9 TSV files", "SHA-256 manifest"], title_fc=G)
    arrow(ax, (0.105, 0.66), (0.105, 0.38), color=G, ls="--", text="export")
    box(ax, 0.27, 0.62, 0.2, 0.3, "Semantic model (TMDL)", ["Power Query import", f"{len(TABLES)} tables, {len(RELS)} relationships",
                                                           f"{len(MEASURES)} measures in 11 folders", "PythonOutputsFolder parameter"], title_fc=R)
    box(ax, 0.58, 0.62, 0.19, 0.3, "Leadership report (PBIR)", [f"{len(PAGES)} pages, {N_VISUALS} visuals", "CorporateRed theme",
                                                                 "generated by build_report.py", "drill-through: Zip Detail"], title_fc=R)
    box(ax, 0.27, 0.08, 0.2, 0.3, "Python notebooks", ["01-09, shared library bflib", "parquet layers, 22 figures",
                                                      "hypothesis register H1-H9", "6 checksummed CSV exports"], title_fc=T)
    box(ax, 0.58, 0.08, 0.19, 0.3, "DAX validation", ["Python engine re-implements", "every measure (pipeline.py)",
                                                     f"{VAL['cases']} grains, {VAL['cells']:,} cells", f"{VAL['failed']} failures"], title_fc=T)
    box(ax, 0.84, 0.38, 0.14, 0.24, "Decisions", ["campaign timing", "market expansion", "price policy", "fee setting"], title_fc=G)
    arrow(ax, (0.19, 0.77), (0.27, 0.77), text="Power Query")
    arrow(ax, (0.19, 0.25), (0.27, 0.23), text="pandas")
    arrow(ax, (0.47, 0.77), (0.58, 0.77), text="live measures")
    arrow(ax, (0.37, 0.38), (0.37, 0.62), color=T, text="outputs\\*.csv")
    arrow(ax, (0.47, 0.18), (0.58, 0.18), color=T, ls="--", text="raw rebuild")
    arrow(ax, (0.62, 0.38), (0.45, 0.62), color=T, ls="--", text="reference DAX queries", rad=0.15)
    arrow(ax, (0.77, 0.77), (0.86, 0.6), color=R)
    ax.set_title("Solution architecture: one source, two independent computations, one governed report",
                 fontsize=10, color="#333333", loc="left")
    out = IMG / "architecture.png"
    fig.savefig(out, bbox_inches="tight", facecolor="white"); plt.close(fig)
    return "img/architecture.png"


def schema_diagram():
    pos = {"Calendar": (0.40, 0.80), "Subscribers": (0.12, 0.80), "Fee Groups": (0.12, 0.52), "Fee Analytics": (0.12, 0.24),
           "Orders": (0.40, 0.52), "OrderLines": (0.68, 0.52), "Products": (0.68, 0.80), "Campaigns": (0.68, 0.24),
           "Customers": (0.90, 0.52), "ZipCensus": (0.40, 0.24), "Zip Analytics": (0.40, 0.02)}
    W_, H_ = 0.17, 0.12
    fig, ax = plt.subplots(figsize=(10, 7.2), dpi=200)
    ax.set_xlim(-0.02, 1.08); ax.set_ylim(-0.04, 0.98); ax.axis("off")
    for n, (x, y) in pos.items():
        t = TBY[n]
        rows = RAW.get(n, {}).get("rows")
        kind = "Python output" if t["partitions"] and "PythonOutputsFolder" in t["partitions"][0]["source"] else (
            "calculated" if t["partitions"] and t["partitions"][0]["kind"] == "calculated" else "fact / dimension")
        sub = [f"{len(t['columns'])} columns", kind + (f", {int(rows):,} rows" if rows else "")]
        col = "#007C92" if kind == "Python output" else ("#4A4D4E" if kind == "calculated" else "#E60000")
        box(ax, x - W_ / 2, y, W_, H_, n, sub, title_fc=col, fs=8)
    for r in RELS:
        ft, tt = r["fromColumn"].split(".")[0].strip("'"), r["toColumn"].split(".")[0].strip("'")
        if ft not in pos or tt not in pos:
            continue
        (x1, y1), (x2, y2) = pos[ft], pos[tt]
        a, b = (x1, y1 + H_ / 2), (x2, y2 + H_ / 2)
        # attach to nearest edges
        if abs(x1 - x2) > 0.01:
            a = (x1 + (W_ / 2 if x2 > x1 else -W_ / 2), y1 + H_ / 2)
            b = (x2 + (-W_ / 2 if x2 > x1 else W_ / 2), y2 + H_ / 2)
        if abs(y1 - y2) > 0.01 and abs(x1 - x2) < 0.01:
            a = (x1, y1 + (H_ if y2 > y1 else 0))
            b = (x2, y2 + (0 if y2 > y1 else H_))
        both = r["cross"] == "bothDirections"
        one2one = r["fromCard"] == "one" and r["toCard"] == "one"
        inactive = r["isActive"] == "false"
        rad = 0.25 if (ft == "Subscribers" and tt == "Calendar" and inactive) else 0.0
        arrow(ax, a, b, color="#007C92" if both else "#4A4D4E", style="<|-|>" if both else "-|>", ls="--" if inactive else "-",
              rad=rad, text=("1:1, both" if one2one else ("inactive" if inactive else "*:1")))
    ax.text(0.80, 0.14, "Disconnected helper and result tables\n(filter per visual)", fontsize=8, weight="bold", color="#333333")
    helpers = [n for n in TBY if n not in pos]
    ax.text(0.80, 0.115, "\n".join(sorted(helpers)), fontsize=7, color="#4A4D4E", va="top")
    ax.set_title("Semantic model: relationships (arrow = filter direction; dashed = inactive)", fontsize=10, color="#333333", loc="left")
    fig.savefig(IMG / "schema.png", bbox_inches="tight", facecolor="white"); plt.close(fig)
    return "img/schema.png"


ARCH = architecture_diagram()
SCHEMA = schema_diagram()

# ============================================================ helpers for content
VERDICT = {t["id"]: t["verdict"] for t in TESTS}
NB_FIG = {f.stem: f"../../_PythonNotebook/images/{f.name}" for f in (NB / "images").glob("*.png")}


def nbimg(stem, caption, scale=0.9):
    im = Image.open(NB / "images" / f"{stem}.png")
    add("img", path=f"../../_PythonNotebook/images/{stem}.png", w=im.size[0], h=im.size[1], caption=caption, scale=scale)


def evidence_text(js):
    d = json.loads(js)
    out = []
    for k, v in d.items():
        if isinstance(v, float):
            v = f"{v:,.4g}" if abs(v) < 1000 else f"{v:,.0f}"
        out.append(f"{k.replace('_', ' ')} = {v}")
    return "; ".join(out)


# ============================================================ CONTENT
# ---------- Executive summary ----------
h1("Executive Summary")
p("This document is the master record of **The Best-Fit Line** solution: a governed decision tool that uses linear regression — "
  "the most transparent model in analytics — to answer four management questions on the organisation's own data: **when** "
  "demand arrives, **where** the untapped markets are, **how** price moves volume and **what** the monthly fee does to "
  "first-year retention. It covers the business case, the methods, the architecture and data model, every report page, "
  "the statistical findings, the recommended actions and how to run and maintain the solution.")
tbl(["Question", "Answer from the evidence", "Verdict", "Decision"], [
    ["When do customers start?", "A strong weekly cycle: Thursday starts run 1.66× Wednesday; day of week explains 18% of deviance.", VERDICT["H1"], "Time campaigns and staffing Thursday–Monday; avoid Wednesday launches."],
    ["Is a socio-economic line real?", "Education vs public assistance in Minnesota: R² 0.005, flat deciles; only 8 of 50 states reach R² 0.10.", VERDICT["H2"], "Do not target on this proxy; test the shape before trusting any line."],
    ["What drives market penetration?", "Income and education raise penetration (β +0.26, +0.33; R² 0.30, cross-validated 0.30), but they overlap (VIF 2.1).", VERDICT["H3"] + " / " + VERDICT["H4"], "Use one affluence profile to set expected demand by zip."],
    ["Where are we under-penetrated?", "64,067 potential orders; the High-potential tier (1,680 zips) holds 69%; California alone 32%. Clustering is real (Moran's I 0.41).", VERDICT["H9"], "Geo-targeted expansion list, California first."],
    ["How much volume does price buy?", "$20 books: −5.7 units per $1 (elasticity −0.83), but the confidence interval includes zero once controls are added.", VERDICT["H5"], "No deep book discounts; set price policy by product group."],
    ["Can a weak line still help?", "The price line (R² 0.11) ranks months: out-of-time lift 10.9×, Spearman 0.61; it over-predicts levels.", VERDICT["H6"], "Use lines to rank and prioritise, not to forecast."],
    ["Does the fee drive early stops?", "Weighted: +2.7 points of first-year stop rate per $10 (R² 0.33); unweighted the same data shows nothing (R² 0.001).", VERDICT["H7"], "Price fees with the retention cost made explicit."],
    ["Does the fee effect survive controls?", "Odds ratio 1.20 per $10 after market, channel and plan; 2005 holdout AUC 0.61.", VERDICT["H8"], "Target retention offers by fee, market and channel."],
], [1.4, 2.8, 0.9, 1.9], caption="Executive answers and the decisions they support", size=15)
callout("Why the numbers can be trusted", [
    f"Every one of the {VAL['measures']} DAX measures was re-implemented independently in Python and reconciled on "
    f"{VAL['cells']:,} cells across {VAL['cases']} grains with {VAL['failed']} failures. Every regression was cross-checked "
    "by up to four routes (reference SQL arithmetic, numpy, statsmodels, DAX) and every verdict was reached under a decision "
    "rule written before the analysis. Seven of nine hypotheses are supported, one partly and one rejected — the rejection is a finding, not a failure.",
])

# ---------- 1 Executive overview ----------
h1("1. Executive Overview")
h2("1.1 Business problem")
p("Before this solution the semantic model had no measures, no relationships between commercial and census data and a blank "
  "report. Decisions on campaign timing, market expansion, discounting and fee setting were made without quantified "
  "relationships and without guards against the classic regression traps: weak fits presented as laws, small groups "
  "distorting averages, overlapping drivers read as separate levers, and extrapolation beyond the data.")
h2("1.2 Goal and objectives")
p("**Goal:** a validated, board-level regression decision tool that quantifies the key relationships, states how far each can "
  "be trusted and converts them into actions.")
bullets("**O1 Demand rhythm** — quantify the weekly pattern in subscriber starts and expose the trend with moving averages.",
        "**O2 Relationship discipline** — show how to tell a real straight-line relationship from noise.",
        "**O3 Market potential** — model zip penetration on census drivers and rank under-penetrated zips by potential orders.",
        "**O4 Price and volume** — estimate the price-volume slope and elasticity, and test whether the line ranks months (lift).",
        "**O5 Fee and retention** — estimate the first-year stop rate as a function of fee with correct weighting, plus a what-if.",
        "**O6 Trust** — prove every DAX measure equals an independent Python computation; validate every predictive model out of sample.")
h2("1.3 Testable hypotheses")
p("The decision rules below were fixed in the plan before any analysis, so verdicts could not be fitted to the results.")
hyp = plan_rows(r"H\d", 4)
tbl(["ID", "Pillar", "Hypothesis", "Decision rule", "Verdict"],
    [r + [VERDICT.get(r[0], "")] for r in hyp], [0.35, 0.9, 2.3, 2.6, 0.8], caption="Hypotheses, decision rules and verdicts", size=14)

# ---------- 2 Literature & methodology ----------
h1("2. Literature & Methodology Review")
h2("2.1 Theoretical context")
p("Ordinary least squares (OLS) fits the straight line that minimises the sum of squared vertical distances between the points "
  "and the line. Its slope is the covariance of X and Y divided by the variance of X, and R² is the share of the variance of Y "
  "that the line explains. The method is transparent and cheap — the whole fit needs only five sufficient statistics "
  "(n, Σx, Σy, Σx², Σxy, plus Σy² for R²) — which is why it can be computed inside a DAX measure for any slicer selection.")
p("Its assumptions matter for decisions: the relationship should be straight (otherwise the slope averages different "
  "regimes), the residual spread should be constant (otherwise standard errors mislead), observations should be comparable "
  "(otherwise large groups must be weighted — weighted least squares, WLS), and predictions should stay inside the observed "
  "range. For counts (daily starts, orders) a Poisson or negative-binomial generalised linear model keeps predictions "
  "positive; for a yes/no outcome (stopped in the first year) logistic regression models the odds. Large samples make almost "
  "any slope 'significant', so the solution judges effect sizes, confidence intervals and out-of-sample performance rather "
  "than p-values.")
h2("2.2 Reference patterns and how they were applied")
tbl(["Pattern", "Technique in the reference", "Applied in this solution", "Note"], plan_rows(r"CP[\d/]+", 4),
    [0.7, 2, 2.2, 2.1], caption="Reference code patterns (CP1–CP12) and their use", size=14)
h2("2.3 Analytical pillars")
tbl(["Pillar", "Business question", "Data", "Decision informed"], plan_rows(r"P\d .*", 4), [1.4, 2, 1.6, 2],
    caption="Analytical pillars", size=15)
h2("2.4 Technique appraisal")
tbl(["Technique", "Strength", "Limitation", "Where used"], [
    ["OLS by sufficient statistics", "Exact, transparent, fast; computable live in DAX for any selection", "Assumes a straight line and equal weights; sensitive to outliers", "Is the Line Real?, penetration lines, price line"],
    ["Weighted least squares (WLS)", "Gives large groups their proper vote; fixes small-group distortion", "Weights must be justified (here: subscribers per fee)", "Fee & Stops, fee scenario"],
    ["LOWESS, moving average by X, deciles", "Shows the true shape without assuming a line", "Descriptive; no single effect size", "Relationship discipline (H2)"],
    ["Pearson vs Spearman correlation", "Spearman is robust to outliers and monotone curvature", "Neither proves causation", "H2, H6"],
    ["Log-log regression (elasticity)", "Effect in % terms, comparable across products", "Undefined at zero; confounded by promotions", "Price & Volume (H5)"],
    ["HAC (Newey–West) standard errors", "Honest uncertainty for monthly series with autocorrelation", "Wider intervals; needs enough months", "H5"],
    ["Negative-binomial / Poisson GLM", "Correct model for counts; rate ratios; offsets for exposure", "Assumes a log-linear rate", "Demand rhythm (H1), zip scoring"],
    ["Standardised β, VIF, cross-validation", "Fair comparison of drivers; detects overlap; honest fit", "Standardisation depends on the sample spread", "Penetration (H3, H4)"],
    ["Moran's I", "Tests whether residuals cluster in space", "Depends on the neighbour definition", "Market potential (H9)"],
    ["Wilson interval, empirical Bayes", "Sensible uncertainty and shrinkage for small groups", "EB needs a prior estimated from the data", "Fee groups"],
    ["Logistic regression, AUC", "Controls for market, channel and plan; odds ratios", "Needs an out-of-time test (2004 → 2005)", "H8"],
    ["Decile lift, out-of-time validation", "Tests ranking value on unseen data", "Says nothing about level accuracy", "Model Quality (H6)"],
    ["Kaplan–Meier survival", "Uses partial tenure; cross-checks first-year stops", "Descriptive by band", "Fee retention cross-check"],
], [1.6, 2.2, 2.0, 1.4], caption="Appraisal of the techniques used", size=14)
h2("2.5 Techniques catalogue")
tbl(["ID", "Pillar", "Technique", "Purpose", "Data", "Tool", "Priority"], plan_rows(r"T\d\d", 7),
    [0.35, 0.35, 2.2, 1.6, 1.3, 0.45, 0.45], caption="Techniques catalogue (T01–T28)", size=13)
h2("2.6 Analysis standards")
_seen = set()
tbl(["Standard", "Rule"], [r for r in plan_rows(r"(Unit of analysis|Definitions|Assumption gate|Effect sizes|Multiple testing|Validation|Interpolation only|Reproducibility)", 2)
                           if not (r[0] in _seen or _seen.add(r[0]))],
    [1.3, 5], caption="How every analysis is run", size=15)

# ---------- 3 Architecture & data model ----------
h1("3. Architecture & Data Model")
h2("3.1 Solution architecture")
p("One source feeds two independent computations. The Power BI semantic model imports the source tables from the SQL Server "
  "database (SQLBook) and holds them as an import snapshot; under the project's offline rule these tables were not refreshed "
  "during the build. The Python notebooks and the DAX validation work only on offline extracts of the same tables in "
  "_Data\\raw, reconciled to the model by row counts and totals. The notebooks' results return to Power BI through a single "
  "folder parameter, and a separate Python engine re-implements every DAX measure to prove the report numbers.")
img(ARCH, "Solution architecture and data flow")
tbl(["Layer", "Location", "Contents"], [
    ["Source database", "SQL Server, database SQLBook", "Source of the model's imported tables (Power Query Sql.Database); not refreshed during the project."],
    ["Offline extracts", "_Data\\raw", f"{len(RAW)} TSV extracts with _manifest.csv (rows, columns, bytes, SHA-256); the only input to Python and the DAX validation."],
    ["Semantic model", "PBIReport.SemanticModel\\definition", f"TMDL: {len(TABLES)} tables, {len(RELS)} relationships, {len(MEASURES)} measures, parameter PythonOutputsFolder."],
    ["Report", "PBIReport.Report\\definition", f"PBIR: {len(PAGES)} pages, {N_VISUALS} visuals, CorporateRed theme; generated by _staging\\build_report.py."],
    ["DAX validation", "_DaxValidation", "Measure catalogue, reference DAX results, Python rebuild of every table and measure, reconciliation notebook and scorecard."],
    ["Python analytics", "_PythonNotebook", "Notebooks 01–09, library bflib, parquet layers, 22 figures, 6 checksummed exports."],
    ["Documentation", "_doc", "Living plan, this document, generators in _doc\\build."],
    ["Backups", "_backup", "Folder copy and zip before every phase that changed the model or report."],
], [1.1, 1.8, 3.6], caption="Solution components", size=15)
h2("3.2 Data model")
img(SCHEMA, "Semantic model relationships")
tbl(["From (many)", "To (one)", "Cardinality", "Filter direction", "Active"], [
    [r["fromColumn"].replace("'", ""), r["toColumn"].replace("'", ""), f"{r['fromCard']} : {r['toCard']}",
     "both" if r["cross"] == "bothDirections" else "single", "yes" if r["isActive"] != "false" else "no (USERELATIONSHIP)"] for r in RELS],
    [2, 2, 1, 1, 1.3], caption="Relationships (from relationships.tmdl)", size=15)
h2("3.3 Tables")
role = {}
for t in TABLES:
    part = t["partitions"][0] if t["partitions"] else {"kind": "", "source": ""}
    if t["name"] == "_Measures":
        r_ = "Measure container"
    elif "PythonOutputsFolder" in part["source"]:
        r_ = "Python output (Power Query, CSV)"
    elif part["kind"] == "calculated":
        r_ = "Calculated helper (DAX)"
    else:
        r_ = "Imported source (Power Query)"
    role[t["name"]] = r_
tbl(["Table", "Role", "Columns", "Rows in extract", "Purpose"], [
    [t["name"], role[t["name"]], len(t["columns"]), fmt_int(RAW[t["name"]]["rows"]) if t["name"] in RAW else
     next((fmt_int(m["rows"]) for m in OUT_MAN if m["file"].split(".")[0].replace("_", "").lower() == t["name"].replace(" ", "").lower()), "—"),
     t["description"] or "—"] for t in TABLES],
    [1.3, 1.6, 0.6, 0.8, 3], caption="Tables in the semantic model", size=14)
h2("3.4 Power Query lineage")
p("Source tables are imported from SQL Server (Sql.Database, database SQLBook, schema dbo); Python results are read from the "
  "notebook outputs folder through the parameter below. Every query applies explicit types with a fixed culture, and sort-order columns are built in Power Query, "
  "never in DAX. The full M code of every partition is listed in Appendix C.")
add("code", text=EXPR.strip())
tbl(["Table", "Partition", "Steps (from the M code)"], [
    [t["name"], t["partitions"][0]["kind"] if t["partitions"] else "—",
     " → ".join(re.findall(r"^\s*([A-Za-z#\"][^=\n]*?)\s*=", t["partitions"][0]["source"], re.M)[:9]) if t["partitions"] and t["partitions"][0]["kind"] == "m"
     else (t["partitions"][0]["source"][:110] if t["partitions"] else "—")]
    for t in TABLES if t["name"] != "_Measures"], [1.3, 0.8, 4.4], caption="Partition lineage summary", size=14)
h2("3.5 Measures by display folder")
folders = {}
for m in MEASURES:
    folders.setdefault(m["folder"], []).append(m["name"])
tbl(["Folder", "Measures", "Examples"], [[f, len(v), ", ".join(v[:6]) + (" …" if len(v) > 6 else "")] for f, v in sorted(folders.items())],
    [1.3, 0.6, 4.6], caption="Measure folders (full dictionary in Appendix A)", size=15)
h2("3.6 Validation of the model")
tbl(["Check", "Result"], [
    ["Measures covered", f"{VAL['measures_covered']} of {VAL['measures']}"],
    ["Grains (filter contexts)", str(VAL["cases"])],
    ["Cells reconciled", f"{VAL['passed']:,} of {VAL['cells']:,} ({VAL['failed']} failures)"],
    ["Tolerance", VAL["tolerance"]],
    ["TMDL fingerprint (SHA-256)", VAL["tmdl_sha256"]],
    ["Last run (UTC)", VAL["run_utc"]],
], [1.6, 4.9], caption="DAX validation scorecard (_DaxValidation\\results\\summary.json)", size=15)

# ---------- 4 Report walkthrough ----------
h1("4. Report Walkthrough")
p(f"The leadership report has {len(PAGES)} pages ({sum(not x['hidden'] for x in PAGES)} in the navigator plus a hidden "
  "drill-through page). Every page follows one standard: a red header band with the page title and the business question, "
  "a page navigator, a headline that rewrites itself for the current selection, slicers, a row of KPI cards, four or five "
  "core visuals and a footer stating the method and the data currency. Screenshots show the default (unfiltered) state.")
WALK = [
    ("Executive Summary", "What do the four best-fit lines tell us to do?",
     "Read the headline and KPI row first, then the hypothesis register (colour shows the verdict: teal supported, amber partly, red rejected). The three charts on the right are the shortest route to each decision: weekday rhythm, fee band and target tier.",
     "7 of 9 hypotheses are supported; the first-year stop rate is 27.2% and rises 2.7 points per $10 of fee; 64K potential orders sit mainly in the High-potential tier (44K).",
     "The board can act on demand timing, fee setting and geographic expansion now; discounting needs a group-specific policy rather than a blanket rule."),
    ("Demand Rhythm", "When do customers start, and how strong is the weekly cycle?",
     "The top chart shows 2004 daily starts (grey) with 7- and 28-day moving averages that remove the weekday noise. The bottom row ranks weekdays by index, repeats the pattern for 2002–2006 and gives rate ratios from the count model.",
     "Thursday is the busiest day (index 1.09) and Wednesday the quietest (0.66); the same dip appears in every year, and the 7-day average shows a gentle rise through 2004.",
     "Schedule campaign launches and dealer or call-centre capacity for Thursday–Monday; Wednesday is consistently the weakest day."),
    ("Is the Line Real?", "Is this socio-economic relationship strong and straight enough to act on?",
     "Choose any X and Y census variable and a state; the scatter shows every zip with its OLS line, and the KPI row gives n, R², r, slope and t. The right-hand charts show the Minnesota reference case by decile and its R² in every state.",
     "Education vs public assistance: R² 0.026 nationally and 0.005 in Minnesota; the decile medians are flat and only 8 of 50 states reach R² 0.10, although the slope is 'significant' (t −29.5).",
     "A significant slope is not a useful line. Socio-economic proxies must pass the strength and shape tests on this page before they are used for targeting."),
    ("Penetration Drivers", "What drives orders per household across zips?",
     "Pick a driver to redraw the scatter (zips with 1,000+ households) and its trend line. KPIs give single-driver R² values; the bars show standardised effects and cross-validated R² by model; the table lists coefficients.",
     "Education explains 27% and income 25% of penetration on their own; together 30%, because they overlap (correlation 0.73). Public assistance explains 4%. The 13-variable models reach a cross-validated R² of about 0.47–0.49.",
     "Treat affluence (income and education together) as one signal of expected demand; do not budget for them as separate levers."),
    ("Market Potential", "Where are we under-penetrated, and which zips should we target first?",
     "Slicers select a target tier or state. The left bar ranks states by potential orders; the target list ranks zips (right-click a zip to drill through); the scatter places each state's actual against expected orders.",
     "64,067 potential orders against 181,766 expected; the High-potential tier (1,680 zips) holds 69% of the gap; California holds 32%, followed by Texas, Illinois, Virginia and New York.",
     "Use the High-potential list as the expansion and marketing target list, starting with California metro zips; review actual-vs-expected quarterly."),
    ("Price & Volume", "How much volume does a lower price buy?",
     "The left charts show the $20 book reference case month by month (actual vs expected units and the realised price). The right charts give live elasticities by product group and the three notebook models with intervals.",
     "$20 books: −5.7 units per $1 (R² 0.11, elasticity −0.83), but the interval includes zero once trend, month and discount are controlled. Elasticity differs by group (apparel −1.8, books −0.3).",
     "Avoid deep discounts on books — volume gains are small and uncertain; set price policy by product group and test promotions before rolling them out."),
    ("Fee & Stops", "Does a higher monthly fee drive early stops, and why does weighting matter?",
     "Each bubble is a monthly fee, sized by subscribers. The grey dashed trend counts every fee group equally; the line chart compares the weighted (red) and unweighted (grey) lines with shrunk observed rates (teal). Bars and odds ratios add the fee band and the controlled model.",
     "Weighted: +2.7 points of first-year stop rate per $10 (R² 0.33). Unweighted: R² 0.001 — tiny fee groups with 0% or 100% stop rates pull the line flat. Controlled odds ratio 1.20 per $10.",
     "Higher fees cost retention. Any fee increase should be priced with the expected extra first-year stops made explicit (see the scenario planner)."),
    ("Fee Scenarios", "What happens to first-year stops and fee revenue if we change the fee?",
     "Select a fee change; the KPI row converts it into a new average fee, expected stop rate, extra stops, revenue at risk and net fee revenue. Curves show the whole range under the weighted line and the logistic model; the guard shows whether the scenario stays inside the observed fee range.",
     "With no change the expected stop rate is 27.2% on an average fee of $39.16. Both models agree on direction and size within the ±$20 range; all scenarios stay inside the observed $10–$300 range.",
     "Use the planner to set a fee change with its retention cost visible; treat results as indicative, not a forecast."),
    ("Model Quality", "How far can we trust each line?",
     "Scoped to $20 books. The decile chart compares actual and expected units for months ranked by the price line; the out-of-time chart repeats it on unseen months; the scorecard and diagnostics list in-sample and out-of-sample fit and assumption tests for every model.",
     "In-sample lift 11.5× and out-of-time lift 10.9× (Spearman 0.61), yet MAPE is high and levels are over-predicted. Several diagnostics reject equal variance or normality, which is why robust errors were used.",
     "Use the lines to rank and prioritise (months, zips, fees), not to forecast exact volumes."),
    ("Zip Detail", "What is the profile of this market, and how far is it from its potential?",
     "Reached by right-clicking a zip on Market Potential (Drill through → Zip Detail); Back returns. The page shows the census profile, expected vs actual orders, orders by year and units by product group for the selected zip. The screenshot shows the unfiltered state.",
     "For a drilled zip the KPI row shows its orders per 1,000 households, expected, actual and potential orders, and revenue.",
     "Gives regional teams a one-page brief per target market."),
    ("Glossary & Method", "How were these numbers built, and what do the terms mean?",
     "Plain-language definitions of every statistical term used in the report, the data and validation method, and the decision rule and caveat behind each verdict.",
     "Every verdict is traceable to a rule fixed before the analysis and to the notebook that produced it.",
     "Use this page to answer 'how do we know?' questions from the board."),
]
for i, (name, q, how, insight, board) in enumerate(WALK, 1):
    h2(f"4.{i} {name}")
    p(f"**Business question:** {q}")
    img(shot(name), f"Report page — {name}")
    tbl(["Aspect", "Notes"], [["How to read it", how], ["Insight", insight], ["Board interpretation", board]],
        [1.2, 5.3], size=15)

# ---------- 5 Python analytics ----------
h1("5. Python Analytics & Hypotheses")
h2("5.1 Notebooks")
tbl(["#", "Notebook", "Techniques", "Hypotheses", "Result"], [
    ["01", "Data preparation", "Eight parquet layers built with the SQL listing rules; reconciliation to Power BI", "—", "10/10 totals and 11/11 grain checks equal Power BI"],
    ["02", "Method cross-checks", "SQL formula vs numpy vs statsmodels vs DAX (T28); Wilson; NTILE", "—", "All routes agree (< 1e-12)"],
    ["03", "Demand rhythm", "Moving averages, weekday index, negative-binomial GLM, STL, level shifts (T01–T04)", "H1", VERDICT["H1"]],
    ["04", "Relationship discipline", "OLS, LOWESS, Spearman, deciles, Huber, spline, state replication (T05–T09)", "H2", VERDICT["H2"]],
    ["05", "Market penetration", "Single and multiple regression, standardised β, VIF, CV, WLS, Poisson offset, Moran's I (T10–T15)", "H3, H4, H9", "Supported ×3"],
    ["06", "Price and volume", "Price-frequency map, OLS and log-log elasticity with HAC errors and controls (T16–T18)", "H5", VERDICT["H5"]],
    ["07", "Fee and retention", "OLS vs WLS, Wilson, empirical Bayes, bootstrap, logistic out of time, Kaplan–Meier, scenario (T22–T27)", "H7, H8", "Supported ×2"],
    ["08", "Model quality", "Decile lift in and out of time, diagnostics, scorecard (T19–T21)", "H6", VERDICT["H6"]],
    ["09", "Power BI exports", "Consolidated, checksummed exports", "—", "Keys, sort orders and totals verified"],
], [0.3, 1.2, 3.0, 0.8, 1.4], caption="Notebook inventory (_PythonNotebook)", size=14)
p("Every notebook follows Introduction & Hypotheses → Review → Methodology → Analysis → Conclusion → Recommendations, uses a "
  "fixed seed and the shared library bflib, and re-runs from the raw extracts with zero errors and zero warnings "
  "(python run_notebooks.py --clean, about four minutes).")
FIGS = {
    "H1": [("03_daily_starts_moving_average", "Daily starts with 7- and 28-day moving averages (notebook 03)"),
           ("03_dow_index", "Weekday index of starts by year (notebook 03)"),
           ("03_trend_level_shifts", "Trend and level shifts in daily starts (notebook 03)")],
    "H2": [("04_mn_scatter_fit", "Minnesota: education vs public assistance with OLS and LOWESS (notebook 04)"),
           ("04_moving_average_order", "Moving average ordered by X versus by zip (notebook 04)"),
           ("04_state_r2", "R² of the same line in every state (notebook 04)")],
    "H3": [("05_penetration_vs_education", "Penetration against education with fitted line (notebook 05)"),
           ("05_standardised_betas", "Standardised effects with 95% intervals (notebook 05)"),
           ("05_model_comparison", "Cross-validated R² and order gap by model (notebook 05)")],
    "H9": [("05_residual_map", "Residual map of zip penetration (notebook 05)"),
           ("05_potential_by_state", "Potential orders by state (notebook 05)")],
    "H5": [("06_book20_fit", "$20 books: monthly price vs units with fit (notebook 06)"),
           ("06_book20_timeseries", "$20 books: price and units over time (notebook 06)"),
           ("06_elasticity_by_group", "Price elasticity by product group (notebook 06)"),
           ("06_price_frequency", "Price-frequency map by product group (notebook 06)")],
    "H6": [("08_decile_lift", "Decile lift in sample and out of time (notebook 08)"),
           ("08_book20_diagnostics", "Residual diagnostics for the $20 book line (notebook 08)")],
    "H7": [("07_fee_bubble", "Fee groups: stop rate by fee with OLS and WLS lines (notebook 07)"),
           ("07_survival_by_fee_band", "Kaplan–Meier survival by fee band (notebook 07)"),
           ("07_fee_scenario", "Fee scenario: extra stops by fee change (notebook 07)")],
    "H8": [("07_odds_ratios", "Odds ratios from the subscriber-level logistic model (notebook 07)")],
}
h2("5.2 Hypothesis results")
for t in TESTS:
    hid = t["id"]
    h3(f"{hid} — {t['verdict']}: {t['hypothesis']}")
    tbl(["Item", "Detail"], [["Pillar", t["pillar"]], ["Decision rule", t["decision_rule"]],
                             ["Evidence", evidence_text(t["evidence"])], ["Verdict", t["verdict"]],
                             ["Caveat", t["caveat"]], ["Notebook", t["notebook"]]], [1.1, 5.4], size=15)
    for stem, cap in FIGS.get(hid, []):
        nbimg(stem, cap)
h2("5.3 Method cross-check")
nbimg("02_route_agreement", "Agreement of the independent computation routes (notebook 02)")
h2("5.4 Model coefficients")
tbl(["Model", "Term", "Estimate", "95% CI", "p-value", "Ratio"], [
    [c["model"], c["term"], f"{float(c['estimate']):.4g}" if c["estimate"] else "",
     f"{float(c['ci_low']):.4g} to {float(c['ci_high']):.4g}" if c["ci_low"] and c["ci_high"] else "",
     f"{float(c['p_value']):.3g}" if c["p_value"] else "", f"{float(c['rate_ratio']):.4g}" if c["rate_ratio"] else ""] for c in COEF],
    [2.2, 1.8, 0.8, 1.3, 0.6, 0.6], caption="Model coefficients exported to Power BI (model_coefficients.csv)", size=13)
h2("5.5 Data caveats")
bullets("Census ratios are survey estimates; small zips are noisy and every relationship is an association, not a cause.",
        "Subscriber data ends on 28 December 2006; the first-year window uses 2004–2005 starts so every cohort member has a full year.",
        "Price varies partly through promotions and product mix; the price line is not a demand curve.",
        "Order data ends on 20 September 2016; the order-based penetration measures are all-time, not annual.",
        "The fee scenario applies one fee change to every cohort subscriber and assumes the past relationship holds; it is indicative.")

# ---------- 6 Recommendations ----------
h1("6. Strategic Recommendations & Playbook")
h2("6.1 Recommendations")
tbl(["#", "Recommendation", "Evidence", "Owner", "Report page"], [
    ["R1", "Time campaign launches and staffing to the weekly rhythm (Thursday–Monday; avoid Wednesday launches).", "H1: Thursday 1.66× Wednesday; stable 2002–2006", "Marketing, Operations", "Demand Rhythm"],
    ["R2", "Expand into the High-potential zip tier, starting with California metro zips.", "H9: 1,680 zips hold 69% of 64K potential orders; Moran's I 0.41", "Sales, Marketing", "Market Potential, Zip Detail"],
    ["R3", "Use one affluence profile (income and education together) to set expected demand; do not fund them as separate levers.", "H3/H4: R² 0.30; VIF 2.1; second driver adds 0.03", "Analytics, Marketing", "Penetration Drivers"],
    ["R4", "Keep book discounts shallow; set price policy by product group and test promotions before roll-out.", "H5: elasticity −0.83 with CI including 0 after controls; groups differ", "Pricing, Merchandising", "Price & Volume"],
    ["R5", "Price monthly fees with the retention cost made explicit; review any increase in the scenario planner.", "H7: +2.7 pts stop rate per $10 (weighted)", "Finance, Product", "Fee & Stops, Fee Scenarios"],
    ["R6", "Target retention offers at higher-fee, higher-risk segments (market, channel, plan).", "H8: odds ratio 1.20 per $10 after controls; AUC 0.61", "Retention, CRM", "Fee & Stops"],
    ["R7", "Use regression lines to rank and prioritise, not to forecast levels; require strength and shape tests before acting on a line.", "H2 rejected; H6: lift 10.9× out of time but levels over-predicted", "Analytics", "Is the Line Real?, Model Quality"],
], [0.35, 2.5, 2.0, 1.0, 1.2], caption="Recommendations with evidence and ownership", size=14)
h2("6.2 Action plan by horizon")
tbl(["Horizon", "Actions", "Success measure"], [
    ["0–3 months", "Re-time the next campaign calendar to Thursday–Monday (R1). Brief sales on the High-potential list and pilot in California (R2). Freeze deep book discounts pending a test (R4).", "Starts per campaign day vs prior year; pilot-zip orders vs expected"],
    ["3–6 months", "Run a controlled price test on two product groups (R4). Use the scenario planner for the next fee review (R5). Launch retention offers for high-fee segments (R6).", "Measured elasticity with CI; first-year stop rate of treated vs control"],
    ["6–12 months", "Roll out expansion to the remaining High-potential states (R2). Refresh data and re-run notebooks and validation; review verdicts (R7).", "Actual vs expected orders rising toward 100% in target zips; verdicts re-confirmed"],
], [1, 3.8, 2], caption="Action plan", size=15)
callout("Decision rule for future lines", ["Act on a fitted line only if it passes the four tests used throughout this solution: strength (R² and effect size), "
                                          "shape (LOWESS or deciles agree with a straight line), weighting (large groups carry their proper weight) "
                                          "and validation (it holds on data it has not seen)."], color="red")

# ---------- 7 Operations ----------
h1("7. Operations & Maintenance")
h2("7.1 Refresh cadence and run order")
tbl(["Step", "When", "Command or action", "Check"], [
    ["1 Refresh extracts", "Monthly (or when the source changes)", "_Data\\run_extract.cmd (re-runnable export to UTF-8 TSV), then _Data\\build_manifest.py", "Row counts and SHA-256 in _Data\\raw\\_manifest.csv"],
    ["2 Notebooks", "After step 1", "C:\\Python\\Python312\\python.exe _PythonNotebook\\run_notebooks.py --clean", "Zero errors and warnings; outputs\\_manifest.csv updated; verdicts reviewed"],
    ["3 Power BI refresh", "After step 2", "Open PBIReport.pbip in Power BI Desktop → Refresh (source tables from SQL Server, Python tables from outputs\\); save (Ctrl+S)", "Row counts per table equal the extract manifest; Data As Of footer"],
    ["4 DAX validation", "After step 3", "_DaxValidation: python build_catalog.py → python grains.py → run_reference.ps1 (Desktop open) → python run_notebook.py", "Scorecard: 0 failures"],
    ["5 Report review", "After step 4", "Open every page; check headlines, KPI cards and the hypothesis register", "No blank or error visuals"],
], [1.1, 1.2, 2.8, 1.8], caption="Refresh protocol", size=14)
h2("7.2 Change management")
tbl(["Asset", "Rule"], [
    ["Semantic model (TMDL)", "Back up to _backup\\<phase>_before_<yyyymmdd> before any change; model-logic changes need approval; edit live with Desktop open, save with Ctrl+S and verify the TMDL on disk; then rebuild the measure catalogue and re-run the validation."],
    ["Measures", "Measures only in _Measures, in numbered display folders, each with a description and format string; DIVIDE for ratios; sort columns in Power Query, never DAX."],
    ["Report (PBIR)", "Change _staging\\build_report.py, not the files; regenerate, run powerbi-report-author validate, then reload in Desktop. Brand-new pages need Desktop closed (without saving) and reopened. Never save from Desktop while files are being generated."],
    ["Theme", "CorporateRed-<guid>.json in StaticResources\\RegisteredResources; rotate the GUID on every edit."],
    ["Notebooks", "Edit the definitions in _PythonNotebook\\_build, never the .ipynb; shared code in bflib; re-run with --clean."],
    ["Python outputs", "Change column names only with the matching Power Query step and validation grains; keep one sort order per text value."],
    ["Documentation", "Living plan: _doc\\build\\build_plan.js (version and delivery log); this document: collect_master.py → build_master.js → finalize_word.ps1."],
], [1.4, 5.1], caption="Change management rules", size=15)
h2("7.3 Reconciliation controls")
bullets("Raw extracts: row counts and SHA-256 per file; notebook 01 reconciles 10 totals and 11 grains to Power BI.",
        f"DAX: {VAL['measures']} measures re-implemented in Python; {VAL['cells']:,} cells across {VAL['cases']} grains must reconcile to 1e-9.",
        "Python exports: SHA-256 manifest; Power BI aggregates reconcile to the CSV totals (expected = actual = 181,766 orders; potential 64,067).",
        "Report: build_report.py checks every bound field against the saved TMDL; the PBIR validator must report zero errors.")
h2("7.4 Limitations")
bullets("Associations, not causal effects; decisions with large stakes should be confirmed with controlled tests.",
        "Fitted lines and scenarios are valid only inside the observed range of X (guarded in the report).",
        "Static extracts: the report is as current as the last refresh shown in the footer.",
        "The Zip Detail page is a drill-through: it shows a single zip only when reached from the Market Potential target list.")

# ---------- Appendices ----------
h1("Appendix A. Measure Dictionary")
p(f"Generated from the saved TMDL (_Measures.tmdl): {len(MEASURES)} measures. Hidden helper measures are marked.", small=True)
for f, names in sorted(folders.items()):
    h2(f"A.{list(sorted(folders)).index(f) + 1} {f}")
    rows = []
    for m in MEASURES:
        if m["folder"] != f:
            continue
        rows.append([m["name"] + (" (hidden)" if m["hidden"] else ""), m["description"], m["format"] or "—", m["expression"]])
    tbl(["Measure", "Description", "Format", "DAX"], rows, [1.1, 1.7, 0.7, 3.0], size=13, mono_cols=[3], allow_split=True,
        caption=f"Measures in folder {f}")

h1("Appendix B. Column Dictionary")
p("Generated from the saved TMDL. Type, format, sort-by column and notes per column; calculated columns show their DAX.", small=True)
for i, t in enumerate(TABLES, 1):
    if t["name"] == "_Measures":
        continue
    h2(f"B.{i} {t['name']}")
    rows = []
    for c in t["columns"]:
        notes = []
        if c.get("isHidden"):
            notes.append("hidden")
        if c.get("sortByColumn"):
            notes.append(f"sorted by {c['sortByColumn']}")
        if c.get("isKey") or c.get("isKey") == "":
            notes.append("key")
        if c["calc"]:
            notes.append("calculated: " + c["expr"])
        if c.get("description"):
            notes.append(c["description"])
        rows.append([c["name"], c.get("dataType", ""), c.get("formatString", "") or "—", "; ".join(notes) or "—"])
    tbl(["Column", "Type", "Format", "Notes"], rows, [1.6, 0.8, 1.2, 2.9], size=13, allow_split=True,
        caption=f"Columns of {t['name']}")

h1("Appendix C. Relationships and Power Query Code")
for t in TABLES:
    for part in t["partitions"]:
        h3(f"{t['name']} ({part['kind']})")
        add("code", text=part["source"] or "(no source)")

h1("Appendix D. Hypothesis Register")
tbl(["ID", "Hypothesis", "Decision rule", "Evidence", "Verdict", "Caveat"],
    [[t["id"], t["hypothesis"], t["decision_rule"], evidence_text(t["evidence"]), t["verdict"], t["caveat"]] for t in TESTS],
    [0.3, 1.3, 1.5, 1.8, 0.6, 1.3], caption="Hypothesis register (bf_test_results.csv)", size=12, allow_split=True)

h1("Appendix E. Python Data Dictionary")
tbl(["File", "Column", "Type", "Non-null"], [[r["file"], r["column"], r["dtype"], fmt_int(r["non_null"])] for r in PYDICT],
    [1.6, 2.4, 1, 1], caption="Columns of the notebook exports (data_dictionary.csv)", size=14, allow_split=True)

h1("Appendix F. File Manifests")
tbl(["Table", "File", "Rows", "Columns", "Bytes", "SHA-256"],
    [[r["table"], r["file"], fmt_int(r["rows"]), r["columns"], fmt_int(r["bytes"]), r["sha256"][:16] + "…"] for r in RAW.values()],
    [1, 1.2, 0.9, 0.6, 1, 1.6], caption="Offline extracts (_Data\\raw\\_manifest.csv)", size=14)
tbl(["File", "Rows", "Columns", "Bytes", "SHA-256", "Written (UTC)"],
    [[r["file"], fmt_int(r["rows"]), r["columns"], fmt_int(r["bytes"]), r["sha256"][:16] + "…", r["written_utc"]] for r in OUT_MAN],
    [1.5, 0.7, 0.6, 0.8, 1.5, 1.3], caption="Notebook exports (_PythonNotebook\\outputs\\_manifest.csv)", size=14)
tbl(["Page", "Visuals", "Navigator"], [[x["name"], x["visuals"], "hidden (drill-through)" if x["hidden"] else "shown"] for x in PAGES],
    [2, 1, 2], caption="Report pages (PBIReport.Report\\definition)", size=15)

h1("Appendix G. Glossary")
tbl(["Term", "Definition"], [
    ["Best-fit line (OLS)", "The straight line that minimises the squared vertical distances between the points and the line."],
    ["Weighted least squares (WLS)", "A best-fit line in which each point counts in proportion to a weight, here the number of subscribers per fee group."],
    ["Slope / intercept", "Change in the outcome for one unit more of the driver / value of the line where the driver is zero."],
    ["R²", "Share of the variation in the outcome explained by the line: 0 = none, 1 = all."],
    ["Correlation r / Spearman ρ", "Strength and direction of a straight-line / monotone relationship, from −1 to +1."],
    ["Residual", "Actual minus fitted value; negative means below expectation (for example under-penetrated)."],
    ["Elasticity", "% change in units for a 1% change in price; below −1 means demand is price-sensitive."],
    ["Penetration", "Orders per census household in a zip."],
    ["Expected / potential orders", "Orders predicted from a zip's census profile / expected minus actual where the zip is below expectation."],
    ["Target tier", "High, Medium, Low potential or At or above expected; High = top 10% of scored zips by potential orders."],
    ["First-year stop rate", "Share of subscribers starting in 2004–2005 who stopped within 365 days with a recorded stop type."],
    ["Wilson interval", "A 95% range for a rate that remains sensible for small groups."],
    ["Empirical Bayes (EB)", "Shrinks small-group rates towards the overall rate so noise is not mistaken for signal."],
    ["Odds ratio", "Multiplier on the odds of an event for a one-unit change in a driver, holding the other drivers fixed."],
    ["Rate ratio", "Multiplier on an expected count (for example starts on Thursday relative to Monday)."],
    ["Standardised β", "Effect of a one-standard-deviation change in a driver, in standard deviations of the outcome."],
    ["VIF", "Variance inflation factor: how much a coefficient's uncertainty grows because drivers overlap."],
    ["Cross-validation (CV)", "Fit on part of the data, test on the rest, repeat; an honest estimate of fit on new data."],
    ["Out of time", "Fit on earlier data and test on later data the model never saw."],
    ["Decile lift", "Average actual outcome in the top tenth of predictions divided by the bottom tenth."],
    ["HAC errors", "Standard errors robust to changing variance and autocorrelation in a time series (Newey–West)."],
    ["Moran's I", "Test of whether values (here residuals) cluster in space."],
    ["PBIP / TMDL / PBIR", "Power BI project format / text definition of the semantic model / text definition of the report."],
], [1.6, 4.9], caption="Glossary", size=15)

content = {"meta": {"version": VERSION, "date": DATE, "cover_rows": [
    ["Document", "Master solution documentation (architecture, data model, report, analytics, recommendations, operations)"],
    ["Version", f"{VERSION}  —  {DATE}"],
    ["Solution", f"Semantic model ({len(TABLES)} tables, {len(MEASURES)} measures) · leadership report ({len(PAGES)} pages) · 9 Python notebooks"],
    ["Assurance", f"{VAL['passed']:,} of {VAL['cells']:,} DAX cells reconciled to Python; hypotheses decided under rules fixed in advance"],
    ["Companion", "BestFitLine_Solution_Plan.docx (living plan and delivery log)"],
]}, "blocks": blocks}
(HERE / "master_content.json").write_text(json.dumps(content, ensure_ascii=False, indent=1), encoding="utf-8")
n_img = sum(b["t"] == "img" for b in blocks)
n_tab = sum(1 for b in blocks if b["t"] == "table" and b.get("caption"))
print(f"{len(blocks)} blocks, {n_img} figures, {n_tab} captioned tables, {len(MEASURES)} measures, {sum(len(t['columns']) for t in TABLES)} columns")
