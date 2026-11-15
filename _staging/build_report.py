"""Deterministic generator for the leadership report (PBIR) of PBIReport.pbip.

Run:  C:\\Python\\Python312\\python.exe _staging\\build_report.py
Writes PBIReport.Report\\definition\\pages\\*, report.json and the CorporateRed theme.
Every field reference is checked against the saved TMDL before anything is written.
Back up PBIReport.Report\\definition first; Power BI Desktop must not save over the files while this runs.
"""
import hashlib
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
REPORT = ROOT / "PBIReport.Report"
DEF = REPORT / "definition"
TMDL = ROOT / "PBIReport.SemanticModel" / "definition" / "tables"

VC_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.9.0/schema.json"
PAGE_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/page/2.1.0/schema.json"
PAGES_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/pagesMetadata/1.1.0/schema.json"

THEME_NAME = "CorporateRed"
THEME_FILE = "CorporateRed-5a1f0c3e.json"

RED, DARK, GREY, MID, LIGHT, TEAL, WHITE, PAGE_BG = "#E60000", "#25282B", "#4A4D4E", "#8F9293", "#E6E6E6", "#007C92", "#FFFFFF", "#F4F4F4"
DATA_COLORS = ["#E60000", "#00869C", "#C77700", "#9C2AA0", "#2E6FD0", "#4A4D4E", "#8F9293", "#7E0000"]

W, H = 1280, 720
X0, CW = 16, 1248
GAP = 8
ROW_A, ROW_A_H = 96, 80          # headline + slicers
ROW_B, ROW_B_H = 184, 82         # KPI card row
GRID_Y, GRID_H = 274, 414        # core visuals
HALF_H = (GRID_H - GAP) // 2     # 203
FOOT_Y = 694


# ---------------------------------------------------------------- model check
def load_model_fields():
    fields = {}
    for f in TMDL.glob("*.tmdl"):
        text = f.read_text(encoding="utf-8")
        m = re.search(r"^table (?:'((?:[^']|'')+)'|(\S+))", text, re.M)
        table = (m.group(1) or m.group(2)).replace("''", "'")
        names = set()
        for mm in re.finditer(r"^\t(?:column|measure) (?:'((?:[^']|'')+)'|([^=\n]+?))(?: =|\s*$)", text, re.M):
            names.add((mm.group(1) or mm.group(2)).replace("''", "'").strip())
        fields[table] = names
    return fields


MODEL = load_model_fields()
USED = []


def check(table, prop):
    USED.append((table, prop))
    if prop not in MODEL.get(table, ()):
        raise KeyError(f"Field not in saved TMDL: {table}[{prop}]")


# ---------------------------------------------------------------- expressions
class Raw(str):
    """Literal already in PBIR form, e.g. Raw('20M') for a fixed-decimal value."""


def lit(v):
    if isinstance(v, Raw):
        return str(v)
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, int):
        return f"{v}L"
    if isinstance(v, float):
        return f"{v:g}D"
    return "'" + str(v).replace("'", "''") + "'"


def L(v):
    return {"expr": {"Literal": {"Value": lit(v)}}}


def num(v):  # numeric formatting values are doubles
    return {"expr": {"Literal": {"Value": f"{float(v):g}D"}}}


def col(c):
    return {"solid": {"color": {"expr": {"Literal": {"Value": f"'{c}'"}}}}}


def props(**kw):
    out = {}
    for k, v in kw.items():
        if isinstance(v, dict):
            out[k] = v
        elif isinstance(v, str) and v.startswith("#") and len(v) == 7:
            out[k] = col(v)
        elif isinstance(v, (int, float)) and not isinstance(v, bool):
            out[k] = num(v)
        else:
            out[k] = L(v)
    return out


def obj(selector=None, **kw):
    o = {"properties": props(**kw)}
    if selector:
        o["selector"] = {"id": selector} if isinstance(selector, str) else selector
    return o


def M(name, table="_Measures"):
    check(table, name)
    return {"Measure": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def C(table, name):
    check(table, name)
    return {"Column": {"Expression": {"SourceRef": {"Entity": table}}, "Property": name}}


def proj(f, display=None):
    kind = "Measure" if "Measure" in f else "Column"
    e = f[kind]
    t, p = e["Expression"]["SourceRef"]["Entity"], e["Property"]
    out = {"field": f, "queryRef": f"{t}.{p}", "nativeQueryRef": p}
    if display:
        out["displayName"] = display
    return out


def qref(f):
    kind = "Measure" if "Measure" in f else "Column"
    e = f[kind]
    return f'{e["Expression"]["SourceRef"]["Entity"]}.{e["Property"]}'


def hexid(*parts, n=20):
    return hashlib.sha1("|".join(parts).encode()).hexdigest()[:n]


# ---------------------------------------------------------------- filters
def _alias_field(f, alias):
    kind = "Measure" if "Measure" in f else "Column"
    return {kind: {"Expression": {"SourceRef": {"Source": alias}}, "Property": f[kind]["Property"]}}


def f_in(f, values, key):
    entity = f["Column"]["Expression"]["SourceRef"]["Entity"]
    return {
        "name": "Filter" + hexid("flt", key, n=20),
        "field": f,
        "type": "Categorical",
        "filter": {
            "Version": 2,
            "From": [{"Name": "a", "Entity": entity, "Type": 0}],
            "Where": [{"Condition": {"In": {"Expressions": [_alias_field(f, "a")],
                                            "Values": [[{"Literal": {"Value": lit(v)}}] for v in values]}}}],
        },
        "howCreated": "User",
    }


def f_ge(f, value, key):
    entity = f["Column"]["Expression"]["SourceRef"]["Entity"]
    return {
        "name": "Filter" + hexid("flt", key, n=20),
        "field": f,
        "type": "Advanced",
        "filter": {
            "Version": 2,
            "From": [{"Name": "a", "Entity": entity, "Type": 0}],
            "Where": [{"Condition": {"Comparison": {"ComparisonKind": 2, "Left": _alias_field(f, "a"),
                                                    "Right": {"Literal": {"Value": lit(value)}}}}}],
        },
        "howCreated": "User",
    }


def bf(result_set, series=None, key=""):
    out = [f_in(C("BF Results", "Result Set"), [result_set], key + "rs")]
    if series:
        out.append(f_in(C("BF Results", "Series"), series, key + "se"))
    return out


# ---------------------------------------------------------------- visual builders
class Page:
    def __init__(self, key, display, title, question, hidden=False):
        self.key, self.display, self.title, self.question, self.hidden = key, display, title, question, hidden
        self.name = hexid("page", key)
        self.visuals = []
        self.z = 0
        self.extra = {}

    def add(self, vkey, vtype, x, y, w, h, query=None, objects=None, vco=None, filters=None, sort=None, extra=None):
        self.z += 1000
        name = hexid(self.key, vkey)
        if any(v["name"] == name for v in self.visuals):
            raise ValueError(f"Duplicate visual key {vkey!r} on page {self.key}")
        visual = {"visualType": vtype}
        if query:
            visual["query"] = {"queryState": {role: {"projections": ps} for role, ps in query.items()}}
            if sort:
                visual["query"]["sortDefinition"] = {"sort": [{"field": f, "direction": d} for f, d in sort], "isDefaultSort": True}
        if objects:
            visual["objects"] = objects
        if vco:
            visual["visualContainerObjects"] = vco
        if query:
            visual["drillFilterOtherVisuals"] = True
        if extra:
            visual.update(extra)
        v = {"$schema": VC_SCHEMA, "name": name,
             "position": {"x": x, "y": y, "z": self.z, "height": h, "width": w, "tabOrder": self.z},
             "visual": visual}
        if filters:
            v["filterConfig"] = {"filters": filters}
        self.visuals.append(v)
        return v


def no_chrome(pad=0):
    return {
        "background": [obj(show=False)],
        "border": [obj(show=False)],
        "dropShadow": [obj(show=False)],
        "padding": [obj(top=pad, bottom=pad, left=pad, right=pad)],
        "title": [obj(show=False)],
        "visualHeader": [obj(show=False)],
    }


def titled(text, sub=None):
    vco = {"title": [obj(show=True, text=text, fontSize=11, fontColor=DARK, bold=True)]}
    vco["subTitle"] = [obj(show=True, text=sub, fontSize=9, fontColor=GREY)] if sub else [obj(show=False)]
    return vco


def textbox(page, key, x, y, w, h, paragraphs):
    """paragraphs: list of (runs, align) where runs = [(text, size, color, bold)]."""
    paras = []
    for runs, align in paragraphs:
        tr = []
        for text, size, color, bold in runs:
            style = {"fontFamily": "Segoe UI Semibold" if bold else "Segoe UI", "fontSize": f"{size}pt", "color": color}
            if bold:
                style["fontWeight"] = "bold"
            tr.append({"value": text, "textStyle": style})
        paras.append({"textRuns": tr, "horizontalTextAlignment": align})
    page.add(key, "textbox", x, y, w, h,
             objects={"general": [{"properties": {"paragraphs": paras}}]},
             vco=no_chrome())


def shape(page, key, x, y, w, h, fill):
    page.add(key, "shape", x, y, w, h,
             objects={"shape": [obj(tileShape="rectangle")],
                      "fill": [obj("default", fillColor=fill, transparency=0)],
                      "outline": [obj(show=False), obj("default", show=False, weight=0, lineColor=WHITE)]},
             vco=no_chrome())


def header(page):
    shape(page, "band", 0, 0, W, 56, RED)
    textbox(page, "title", 16, 4, 640, 30, [([(page.title, 18, WHITE, True)], "left")])
    textbox(page, "question", 16, 32, 900, 20, [([(page.question, 10, WHITE, False)], "left")])
    page.add("nav", "pageNavigator", X0, 62, CW, 28,
             objects={
                 "pages": [obj(showHiddenPages=False, showTooltipPages=False)],
                 "layout": [obj(cellPadding=4)],
                 "text": [obj("default", fontSize=9, fontColor=GREY, leftMargin=L(2), rightMargin=L(2)),
                          obj("selected", fontColor=WHITE, bold=False)],
                 "fill": [obj("default", fillColor="#FFFFFF", transparency=0), obj("selected", fillColor=RED, transparency=0),
                          obj("hover", fillColor="#FDE6E6", transparency=0)],
                 "outline": [obj("default", show=True, lineColor=LIGHT, weight=1)],
                 "shape": [obj("default", tileShape="rectangleRounded")],
             },
             vco=no_chrome())


def footer(page, method):
    textbox(page, "method", X0, FOOT_Y, 900, 22, [([("Method: ", 8, GREY, True), (method, 8, GREY, False)], "left")])
    card(page, "asof", 920, FOOT_Y - 2, 344, 26, [(M("Data As Of"), None)], value_size=8, label=False, align="right",
         value_color=GREY, plain=True)


def card(page, key, x, y, w, h, measures, value_size=20, label_size=10, label=True, align="center",
         value_color=DARK, wrap=False, plain=False, vco_extra=None):
    objects = {
        "value": [obj("default", fontSize=value_size, fontColor=value_color, horizontalAlignment=align, textWrap=wrap)],
        "label": [obj("default", show=label, fontSize=label_size, fontColor=GREY, position="belowValue")],
        "padding": [obj("default", paddingUniform=0 if plain else 8)],
        "layout": [obj("default", paddingUniform=0, **({"backgroundShow": False} if plain else {}))],
        "outline": [obj(show=False), obj("default", show=False, weight=0, lineColor=WHITE)] if plain else None,
    }
    objects = {k: v for k, v in objects.items() if v}
    vco = no_chrome(0) if plain else {
        "padding": [obj(top=4, bottom=4, left=4, right=4)],
        "title": [obj(show=False)],
    }
    if vco_extra:
        vco.update(vco_extra)
    page.add(key, "cardVisual", x, y, w, h, query={"Data": [proj(f, d) for f, d in measures]}, objects=objects, vco=vco)


def headline(page, measure, w):
    card(page, "headline", X0, ROW_A, w, ROW_A_H, [(M(measure), None)], value_size=12, label=False, align="left",
         value_color=DARK, wrap=True,
         vco_extra={"border": [obj(show=True, color=RED, width=0)],
                    "background": [obj(show=True, color="#FFFFFF", transparency=0)]})


def static_headline(page, text, w):
    page.add("headline_bg", "shape", X0, ROW_A, w, ROW_A_H,
             objects={"shape": [obj(tileShape="rectangle")],
                      "fill": [obj("default", fillColor=WHITE, transparency=0)],
                      "outline": [obj(show=False), obj("default", show=False, weight=0, lineColor=WHITE)]},
             vco=no_chrome())
    textbox(page, "headline", X0 + 10, ROW_A + 10, w - 20, ROW_A_H - 20, [([(text, 13, DARK, False)], "left")])


def kpis(page, measures):
    card(page, "kpis", X0, ROW_B, CW, ROW_B_H, measures, value_size=20, label_size=10)


def slicers(page, fields):
    """fields: list of (field, title, single). Right-aligned in row A; returns headline width."""
    n = len(fields)
    sw = 160
    x = X0 + CW - n * sw - (n - 1) * GAP
    for i, (f, t, single) in enumerate(fields):
        objects = {"data": [obj(mode="Dropdown")],
                   "header": [obj(show=True, text=t, textSize=10, fontColor=DARK)]}
        if single:
            objects["selection"] = [obj(singleSelect=True, strictSingleSelect=False)]
        page.add(f"slicer{i}", "slicer", x + i * (sw + GAP), ROW_A, sw, ROW_A_H,
                 query={"Values": [proj(f)]}, objects=objects,
                 vco={"padding": [obj(top=8, bottom=8, left=8, right=8)], "title": [obj(show=False)]})
    return CW - (n * sw + n * GAP) if n else CW


def chart(page, key, vtype, x, y, w, h, title, query, sub=None, filters=None, sort=None, objects=None,
          legend=None, labels=False, colors=None):
    objs = dict(objects or {})
    if legend is not None:
        objs.setdefault("legend", [obj(show=legend, position="Top", fontSize=9)])
    if vtype in ("lineChart", "columnChart", "clusteredColumnChart", "clusteredBarChart", "barChart"):
        objs.setdefault("labels", [obj(show=labels, fontSize=8)])
    if colors:
        dp = objs.setdefault("dataPoint", [])
        for f, c in colors:
            dp.append({"properties": {"fill": col(c)}, "selector": {"metadata": qref(f)}})
    page.add(key, vtype, x, y, w, h, query=query, objects=objs or None, vco=titled(title, sub), filters=filters, sort=sort)


def table(page, key, x, y, w, h, title, fields, sub=None, filters=None, sort=None, objects=None, vtype="tableEx",
          totals=False, widths=None):
    objects = dict(objects or {})
    if vtype == "tableEx":
        objects.setdefault("total", [obj(totals=totals)])
        objects.setdefault("columnHeaders", [obj(wordWrap=True)])
        if widths:
            objects["values"] = objects.get("values", []) + [obj(wordWrap=True)]
            objects["columnWidth"] = [{"properties": {"value": num(wv)}, "selector": {"metadata": qref(f)}}
                                      for (f, _), wv in zip(fields, widths) if wv]
    if vtype == "tableEx":
        q = {"Values": [proj(f, d) for f, d in fields]}
    else:
        q = fields
    page.add(key, vtype, x, y, w, h, query=q, objects=objects, vco=titled(title, sub), filters=filters, sort=sort)


# ---------------------------------------------------------------- pages
pages = []
ASC, DESC = "Ascending", "Descending"


def series_colors(values):
    """Fixed colour per BF Results series value (colour follows the entity, never its rank)."""
    f = C("BF Results", "Series")
    return {"dataPoint": [{"properties": {"fill": col(c)},
                           "selector": {"data": [{"scopeId": {"Comparison": {"ComparisonKind": 0, "Left": f,
                                                                               "Right": {"Literal": {"Value": lit(v)}}}}}]}}
                          for v, c in values.items()]}


def bfq(series_role=True):
    q = {"Category": [proj(C("BF Results", "Item"))], "Y": [proj(M("Result Value"))]}
    if series_role:
        q["Series"] = [proj(C("BF Results", "Series"))]
    return q


ITEM_ASC = [(C("BF Results", "Item"), ASC)]

LEFT_W = 620
RIGHT_X = X0 + LEFT_W + GAP          # 644
RIGHT_W = CW - LEFT_W - GAP          # 620
RHALF_W = (RIGHT_W - GAP) // 2       # 306
LOW_Y = GRID_Y + HALF_H + GAP        # 485

# 01 Executive Summary -------------------------------------------------------
p = Page("p01", "Executive Summary", "Executive Summary",
         "What do the four best-fit lines tell us to do?")
header(p)
hw = slicers(p, [(C("Subscribers", "Market"), "Market", False), (C("Subscribers", "Channel"), "Channel", False)])
headline(p, "Headline Hypotheses", hw)
kpis(p, [(M("Hypotheses Supported"), "Hypotheses supported"),
         (M("First-Year Stop Rate"), "First-year stop rate"),
         (M("Stop Rate per $10 Fee"), "Change per $10 fee"),
         (M("Penetration"), "Orders per household"),
         (M("Book $20 Elasticity"), "$20 book price elasticity"),
         (M("Zip Potential Orders (Model)"), "Potential orders (gap)")])
verdict_colour = {"values": [{"properties": {"fontColor": {"solid": {"color": {"expr": M("Colour Verdict")}}}},
                              "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}],
                                           "metadata": "BF Test Results.Verdict"}}]}
table(p, "verdicts", X0, GRID_Y, LEFT_W, GRID_H, "Hypothesis register: verdicts under rules fixed before the analysis",
      [(C("BF Test Results", "ID"), "ID"), (C("BF Test Results", "Hypothesis"), "Hypothesis"),
       (C("BF Test Results", "Verdict"), "Verdict")],
      sort=[(C("BF Test Results", "ID"), ASC)], objects=verdict_colour, widths=[40, 420, 110])
chart(p, "dow", "clusteredColumnChart", RIGHT_X, GRID_Y, RHALF_W, HALF_H, "Starts by weekday (index, 1 = average)",
      {"Category": [proj(C("Calendar", "DOW"))], "Y": [proj(M("DOW Index"), "Weekday index")]},
      sort=[(M("DOW Index"), DESC)], labels=True)
chart(p, "feeband", "clusteredColumnChart", RIGHT_X + RHALF_W + GAP, GRID_Y, RHALF_W, HALF_H, "First-year stop rate by fee band",
      {"Category": [proj(C("Fee Analytics", "Fee Band"))], "Y": [proj(M("First-Year Stop Rate"), "First-year stop rate")]},
      sort=[(C("Fee Analytics", "Fee Band"), ASC)], labels=True)
chart(p, "tier", "clusteredBarChart", RIGHT_X, LOW_Y, RIGHT_W, HALF_H, "Potential orders by zip target tier",
      {"Category": [proj(C("Zip Analytics", "Tier"))], "Y": [proj(M("Zip Potential Orders (Model)"), "Potential orders")]},
      sort=[(C("Zip Analytics", "Tier"), ASC)], labels=True, sub="Expected minus actual orders from each zip's census profile")
footer(p, "verdicts from notebooks 03-08 under decision rules fixed in the plan; KPIs are live DAX measures validated cell by cell against Python.")
pages.append(p)

# 02 Demand Rhythm ------------------------------------------------------------
p = Page("p02", "Demand Rhythm", "Demand Rhythm", "When do customers start, and how strong is the weekly cycle?")
header(p)
hw = slicers(p, [(C("Calendar", "Year"), "Year", False), (C("Subscribers", "Market"), "Market", False),
                 (C("Subscribers", "Channel"), "Channel", False)])
headline(p, "Headline Demand", hw)
kpis(p, [(M("Subscriber Starts"), "Subscriber starts"), (M("Avg Starts per Day"), "Starts per day"),
         (M("Start Days"), "Days in window"), (M("Subscriber Stops"), "Subscriber stops"),
         (M("Active Subscribers"), "Active at cut-off")])
chart(p, "daily", "lineChart", X0, GRID_Y, CW, HALF_H, "Daily starts with 7- and 28-day moving averages",
      {"Category": [proj(C("Calendar", "Date"))],
       "Y": [proj(M("Subscriber Starts"), "Daily starts"), proj(M("Starts 7D MA"), "7-day average"),
             proj(M("Starts 28D MA"), "28-day average")]},
      legend=True, colors=[(M("Subscriber Starts"), LIGHT), (M("Starts 7D MA"), RED), (M("Starts 28D MA"), DARK)],
      filters=[f_in(C("Calendar", "Year"), [2004], "p02year")],
      sub="Calendar year 2004 shown; other visuals follow the Year slicer")
W3 = (CW - 2 * GAP) // 3
chart(p, "dowidx", "clusteredColumnChart", X0, LOW_Y, W3, HALF_H, "Weekday index (1 = average day)",
      {"Category": [proj(C("Calendar", "DOW"))], "Y": [proj(M("DOW Index"), "Weekday index")]},
      sort=[(M("DOW Index"), DESC)], labels=True)
chart(p, "byyear", "lineChart", X0 + W3 + GAP, LOW_Y, W3, HALF_H, "Weekday index by year, 2002-2006 (notebook 03)",
      bfq(), filters=bf("demand_dow_index_by_year", key="p02by"), sort=ITEM_ASC, legend=True,
      objects=series_colors({"index_2002": "#2E6FD0", "index_2003": "#9C2AA0", "index_2004": RED,
                             "index_2005": "#C77700", "index_2006": "#00869C"}))
chart(p, "rr", "clusteredBarChart", X0 + 2 * (W3 + GAP), LOW_Y, CW - 2 * (W3 + GAP), HALF_H,
      "Rate ratio vs Monday, 2004 (negative binomial)",
      {"Category": [proj(C("BF Results", "Item"))], "Y": [proj(M("Result Value"), "Rate ratio")]},
      filters=bf("demand_dow_rate_ratios", ["rate_ratio"], key="p02rr"), sort=ITEM_ASC, labels=True)
footer(p, "trailing moving averages (reference pattern 1); weekday index = starts per weekday / average; rate ratios from a negative-binomial GLM (notebook 03).")
pages.append(p)

# 03 Is the Line Real? ------------------------------------------------------------
p = Page("p03", "Is the Line Real?", "Is the Line Real?",
         "Is this socio-economic relationship strong and straight enough to act on?")
header(p)
hw = slicers(p, [(C("Census X", "X Variable"), "X variable", True), (C("Census Y", "Y Variable"), "Y variable", True),
                 (C("ZipCensus", "Stab"), "State", False)])
headline(p, "Headline Relationship", hw)
kpis(p, [(M("Fit n"), "Zips"), (M("Fit R²"), "R²"), (M("Fit r"), "Correlation r"),
         (M("Fit Slope"), "Slope"), (M("Fit Slope t"), "Slope t-statistic")])
p.add("scatter", "scatterChart", X0, GRID_Y, LEFT_W, GRID_H,
      query={"Category": [proj(C("ZipCensus", "zcta5"), "Zip")],
             "X": [proj(M("Census X Value"), "X")], "Y": [proj(M("Census Y Value"), "Y")]},
      objects={"trend": [obj(show=True, lineColor=RED, width=3, displayName="Best-fit line", style="solid")],
               "dataPoint": [obj(defaultColor=MID)],
               "legend": [obj(show=False)]},
      vco={"title": [{"properties": {"show": L(True), "text": {"expr": M("Title Relationship")},
                                     "fontSize": num(11), "fontColor": col(DARK), "bold": L(True)}}],
           "subTitle": [obj(show=True, text="Each dot is a zip; red line = ordinary least squares fit", fontSize=9, fontColor=GREY)]})
chart(p, "deciles", "clusteredColumnChart", RIGHT_X, GRID_Y, RIGHT_W, HALF_H,
      "Minnesota: public assistance by education decile (notebook 04)",
      {"Category": [proj(C("BF Results", "Item"), "Education decile")], "Y": [proj(M("Result Value"), "Median % on public assistance")]},
      filters=bf("relationship_mn_education_deciles", ["assist_median"], key="p03dec"), sort=ITEM_ASC, labels=False,
      sub="A real line would rise or fall across the deciles; this one is flat")
chart(p, "states", "clusteredColumnChart", RIGHT_X, LOW_Y, RIGHT_W, HALF_H,
      "R² of education vs public assistance, by state (notebook 04)",
      {"Category": [proj(C("BF Results", "Item"), "State")], "Y": [proj(M("Result Value"), "R²")]},
      filters=bf("relationship_state_fits", ["r2"], key="p03st"), sort=[(M("Result Value"), DESC)],
      sub="Only 8 of 50 states reach R² 0.10")
footer(p, "OLS on zip-level census values from centred sufficient statistics; Minnesota education vs public assistance is the reference case (CP3).")
pages.append(p)

# 04 Market Penetration Drivers ---------------------------------------------------
p = Page("p04", "Penetration Drivers", "Market Penetration Drivers", "What drives orders per household across zips?")
header(p)
hw = slicers(p, [(C("Census X", "X Variable"), "Driver (X)", True), (C("ZipCensus", "Stab"), "State", False)])
headline(p, "Headline Penetration", hw)
kpis(p, [(M("Penetration"), "Orders per household"), (M("Orders per 1,000 HH"), "Orders per 1,000 HH"),
         (M("Pen R² Income"), "R² income"), (M("Pen R² Education"), "R² education"),
         (M("Pen R² Public Assistance"), "R² public assistance"), (M("Pen Model Zips"), "Model zips")])
p.add("scatter", "scatterChart", X0, GRID_Y, LEFT_W, GRID_H,
      query={"Category": [proj(C("ZipCensus", "zcta5"), "Zip")],
             "X": [proj(M("Census X Value"), "Driver")], "Y": [proj(M("Penetration"), "Orders per household")]},
      objects={"trend": [obj(show=True, lineColor=RED, width=3, displayName="Best-fit line", style="solid")],
               "dataPoint": [obj(defaultColor=MID)],
               "legend": [obj(show=False)]},
      vco=titled("Penetration against the selected driver (zips with 1,000+ households)",
                 "Each dot is a zip; red line = unweighted trend"),
      filters=[f_ge(C("ZipCensus", "TotHHs"), 1000, "p04hh")])
chart(p, "betas", "clusteredBarChart", RIGHT_X, GRID_Y, RHALF_W, HALF_H, "Standardised effect (beta)",
      {"Category": [proj(C("BF Results", "Item"), "Driver")], "Y": [proj(M("Result Value"), "Beta")]},
      filters=bf("penetration_standardised_betas", ["beta"], key="p04b"), sort=[(M("Result Value"), DESC)], labels=True,
      sub="Three-predictor model (notebook 05)")
chart(p, "models", "clusteredBarChart", RIGHT_X + RHALF_W + GAP, GRID_Y, RHALF_W, HALF_H, "Cross-validated R² by model",
      {"Category": [proj(C("BF Results", "Item"), "Model")], "Y": [proj(M("Result Value"), "CV R²")]},
      filters=bf("penetration_model_comparison", ["cv_r2"], key="p04m"), sort=[(M("Result Value"), DESC)], labels=True,
      sub="5-fold, chapter universe (notebook 05)")
table(p, "coef", RIGHT_X, LOW_Y, RIGHT_W, HALF_H, "Penetration models: coefficients with 95% intervals",
      [(C("Model Coefficients", "Model"), "Model"), (C("Model Coefficients", "Term"), "Term"),
       (M("Coefficient"), "Estimate")],
      filters=[f_in(C("Model Coefficients", "Model"), ["Penetration standardised (three predictors)",
                                                       "Penetration standardised (income + education)"], "p04c")])
footer(p, "penetration = orders in census zips / households; model universe = zips with 1,000+ households and at least one order (CP11-CP12).")
pages.append(p)

# 05 Market Potential -----------------------------------------------------------
p = Page("p05", "Market Potential", "Market Potential", "Where are we under-penetrated, and which zips should we target first?")
header(p)
hw = slicers(p, [(C("Zip Analytics", "Tier"), "Target tier", False), (C("ZipCensus", "Stab"), "State", False)])
headline(p, "Headline Market Potential", hw)
kpis(p, [(M("Zip Potential Orders (Model)"), "Potential orders"), (M("Zip Expected Orders (Model)"), "Expected orders"),
         (M("Zip Actual Orders (Scored)"), "Actual orders"), (M("Zip Actual vs Expected"), "Actual vs expected"),
         (M("High-Potential Zips"), "High-potential zips"), (M("Share of National Gap"), "Share of national gap")])
chart(p, "state", "clusteredBarChart", X0, GRID_Y, 300, GRID_H, "Potential orders by state",
      {"Category": [proj(C("ZipCensus", "Stab"), "State")], "Y": [proj(M("Zip Potential Orders (Model)"), "Potential orders")]},
      sort=[(M("Zip Potential Orders (Model)"), DESC)])
table(p, "targets", X0 + 308, GRID_Y, 636, GRID_H, "Target list: zips ranked by potential orders (right-click a zip to drill through)",
      [(C("ZipCensus", "zcta5"), "Zip"), (C("ZipCensus", "ZIPName"), "Name"), (C("ZipCensus", "Stab"), "State"),
       (C("Zip Analytics", "Tier"), "Tier"), (M("Zip Expected Orders (Model)"), "Expected"),
       (M("Zip Actual Orders (Scored)"), "Actual"), (M("Zip Potential Orders (Model)"), "Potential"),
       (M("Zip Actual vs Expected"), "Actual vs expected")],
      sort=[(M("Zip Potential Orders (Model)"), DESC)], totals=True)
RX = X0 + 308 + 636 + GAP
RW = CW - (RX - X0)
chart(p, "tiers", "clusteredColumnChart", RX, GRID_Y, RW, HALF_H, "Potential orders by tier",
      {"Category": [proj(C("Zip Analytics", "Tier"), "Tier")], "Y": [proj(M("Zip Potential Orders (Model)"), "Potential orders")]},
      sort=[(C("Zip Analytics", "Tier"), ASC)], labels=True)
p.add("stscatter", "scatterChart", RX, LOW_Y, RW, HALF_H,
      query={"Category": [proj(C("ZipCensus", "Stab"), "State")],
             "X": [proj(M("Zip Expected Orders (Model)"), "Expected orders")],
             "Y": [proj(M("Zip Actual Orders (Scored)"), "Actual orders")],
             "Size": [proj(M("Zip Potential Orders (Model)"), "Potential orders")]},
      objects={"dataPoint": [obj(defaultColor=RED)], "legend": [obj(show=False)],
               "categoryLabels": [obj(show=False)]},
      vco=titled("States: actual vs expected orders", "Below the diagonal = under-penetrated"))
footer(p, "expected orders from a Poisson model with a household offset on 13 census variables (notebook 05); High tier = top 10% of scored zips by potential.")
pages.append(p)

# 06 Price & Volume --------------------------------------------------------------
p = Page("p06", "Price & Volume", "Price & Volume", "How much volume does a lower price buy?")
header(p)
hw = slicers(p, [(C("Products", "GroupName"), "Product group", False), (C("Calendar", "Year"), "Year", False)])
headline(p, "Headline Price", hw)
kpis(p, [(M("Price Months"), "Months (selection)"), (M("Price Slope"), "Units per $1 (selection)"),
         (M("Price R²"), "R² (selection)"), (M("Price Elasticity"), "Elasticity (selection)"), (M("Book $20 Elasticity"), "$20 book elasticity"),
         (M("Avg Unit Price"), "Average unit price")])
chart(p, "units", "lineChart", X0, GRID_Y, LEFT_W, HALF_H, "$20 books: actual vs price-line expected units by month",
      bfq(), filters=bf("price_book20_months", ["units", "expected_units"], key="p06u"), sort=ITEM_ASC, legend=True,
      objects=series_colors({"units": RED, "expected_units": MID}),
      sub="Notebook 06; expected = the monthly price line")
chart(p, "price", "lineChart", X0, LOW_Y, LEFT_W, HALF_H, "$20 books: average realised price by month",
      {"Category": [proj(C("BF Results", "Item"), "Month")], "Y": [proj(M("Result Value"), "Average price ($)")]},
      filters=bf("price_book20_months", ["avg_price"], key="p06p"), sort=ITEM_ASC)
chart(p, "elastic", "clusteredBarChart", RIGHT_X, GRID_Y, RIGHT_W, HALF_H, "Price elasticity by product group (live)",
      {"Category": [proj(C("Products", "GroupName"), "Product group")], "Y": [proj(M("Price Elasticity"), "Elasticity")]},
      sort=[(M("Price Elasticity"), ASC)], labels=True, sub="Log-log slope across months; below -1 = price-sensitive")
table(p, "models", RIGHT_X, LOW_Y, RIGHT_W, HALF_H, "$20 books: three price models (notebook 06)",
      {"Rows": [proj(C("BF Results", "Item"), "Model")], "Columns": [proj(C("BF Results", "Series"), "Statistic")],
       "Values": [proj(M("Result Value"), "Value")]},
      filters=bf("price_book20_models", key="p06m"), vtype="pivotTable",
      objects={"subTotals": [obj(rowSubtotals=False, columnSubtotals=False)]})
footer(p, "monthly units regressed on monthly average price (reference pattern 5); HAC errors and controls in notebook 06.")
pages.append(p)

# 07 Fee & First-Year Stops -----------------------------------------------------
p = Page("p07", "Fee & Stops", "Fee & First-Year Stops", "Does a higher monthly fee drive early stops, and why does weighting matter?")
header(p)
hw = slicers(p, [(C("Subscribers", "Market"), "Market", False), (C("Subscribers", "Channel"), "Channel", False),
                 (C("Fee Analytics", "Fee Band"), "Fee band", False)])
headline(p, "Headline Fee", hw)
kpis(p, [(M("Cohort Subscribers"), "2004-05 cohort"), (M("First-Year Stop Rate"), "First-year stop rate"),
         (M("Stop Rate per $10 Fee"), "Change per $10 (weighted)"), (M("WLS Fee R²"), "R² weighted"),
         (M("OLS Fee R²"), "R² unweighted"), (M("Fee Groups with Subscribers"), "Fee groups")])
p.add("bubble", "scatterChart", X0, GRID_Y, LEFT_W, GRID_H,
      query={"Category": [proj(C("Fee Groups", "Monthly Fee"), "Monthly fee")],
             "X": [proj(M("Avg Cohort Fee"), "Monthly fee ($)")],
             "Y": [proj(M("First-Year Stop Rate"), "First-year stop rate")],
             "Size": [proj(M("Cohort Subscribers"), "Subscribers")]},
      objects={"trend": [obj(show=True, lineColor=GREY, width=2, displayName="Unweighted trend", style="dashed")],
               "dataPoint": [obj(defaultColor=RED)], "legend": [obj(show=False)]},
      vco=titled("Stop rate by monthly fee; bubble size = subscribers",
                 "Grey dashed = unweighted trend: tiny fee groups pull it flat"))
chart(p, "lines", "lineChart", RIGHT_X, GRID_Y, RIGHT_W, HALF_H, "Weighted vs unweighted line, with shrunk observed rates",
      {"Category": [proj(C("Fee Groups", "Monthly Fee"), "Monthly fee")],
       "Y": [proj(M("Expected Stop Rate (WLS)"), "Weighted line (WLS)"), proj(M("Expected Stop Rate (OLS)"), "Unweighted line (OLS)"),
             proj(M("EB Stop Rate"), "Observed, shrunk (EB)")]},
      legend=True, colors=[(M("Expected Stop Rate (WLS)"), RED), (M("Expected Stop Rate (OLS)"), MID), (M("EB Stop Rate"), TEAL)],
      objects={"categoryAxis": [obj(axisType="Scalar")]},
      sub="Empirical-Bayes rates from notebook 07")
chart(p, "feeband", "clusteredColumnChart", RIGHT_X, LOW_Y, RHALF_W, HALF_H, "Stop rate by fee band",
      {"Category": [proj(C("Fee Analytics", "Fee Band"), "Fee band")], "Y": [proj(M("First-Year Stop Rate"), "First-year stop rate")],
       "Tooltips": [proj(M("Stop Rate Wilson Low"), "95% low"), proj(M("Stop Rate Wilson High"), "95% high"),
                    proj(M("Cohort Subscribers"), "Subscribers")]},
      sort=[(C("Fee Analytics", "Fee Band"), ASC)], labels=True, sub="Tooltip shows the 95% Wilson interval")
chart(p, "odds", "clusteredBarChart", RIGHT_X + RHALF_W + GAP, LOW_Y, RHALF_W, HALF_H, "Odds ratios, subscriber-level logistic",
      {"Category": [proj(C("BF Results", "Item"), "Term")], "Y": [proj(M("Result Value"), "Odds ratio")]},
      filters=bf("fee_odds_ratios", ["odds_ratio"], key="p07or"), sort=[(M("Result Value"), DESC)], labels=True,
      sub="Controls for market, channel, rate plan (notebook 07)")
footer(p, "first-year stop = stop within 365 days, 2004-05 starts; WLS weights each fee group by subscribers (CP9-CP10); OLS counts groups equally (CP7-CP8).")
pages.append(p)

# 08 Fee Scenario Planner -------------------------------------------------------
p = Page("p08", "Fee Scenarios", "Fee Scenario Planner", "What happens to first-year stops and fee revenue if we change the fee?")
header(p)
hw = slicers(p, [(C("Fee Change", "Fee Change"), "Fee change ($)", True), (C("Subscribers", "Market"), "Market", False)])
headline(p, "Headline Scenario", hw)
kpis(p, [(M("Fee Change Value"), "Fee change"), (M("Scenario Avg Fee"), "New average fee"),
         (M("Scenario Stop Rate"), "Expected stop rate"), (M("Scenario Extra Stops"), "Extra first-year stops"),
         (M("Scenario Revenue at Risk"), "Revenue at risk"), (M("Scenario Net Fee Revenue Change"), "Net fee revenue change")])
chart(p, "extra", "lineChart", X0, GRID_Y, LEFT_W, HALF_H, "Extra first-year stops by fee change: two models",
      {"Category": [proj(C("BF Results", "X Value"), "Fee change ($)")], "Y": [proj(M("Result Value"), "Extra stops")],
       "Series": [proj(C("BF Results", "Series"), "Model")]},
      filters=bf("fee_scenario", ["extra_stops_wls", "extra_stops_logit_2005"], key="p08x"), legend=True,
      objects={**series_colors({"extra_stops_wls": RED, "extra_stops_logit_2005": MID}), "categoryAxis": [obj(axisType="Scalar")]},
      sub="Weighted line vs logistic model (notebook 07)")
chart(p, "net", "lineChart", X0, LOW_Y, LEFT_W, HALF_H, "Net annual fee revenue change by fee change ($)",
      {"Category": [proj(C("BF Results", "X Value"), "Fee change ($)")], "Y": [proj(M("Result Value"), "Net fee revenue change")]},
      filters=bf("fee_scenario", ["net_fee_revenue_wls"], key="p08n"), objects={"categoryAxis": [obj(axisType="Scalar")]})
chart(p, "rate", "lineChart", RIGHT_X, GRID_Y, RIGHT_W, HALF_H, "Expected first-year stop rate by fee change",
      {"Category": [proj(C("BF Results", "X Value"), "Fee change ($)")], "Y": [proj(M("Result Value"), "Stop rate")]},
      filters=bf("fee_scenario", ["stop_rate_wls"], key="p08r"), objects={"categoryAxis": [obj(axisType="Scalar")]})
card(p, "guard", RIGHT_X, LOW_Y, RIGHT_W, HALF_H,
     [(M("Observed Fee Min"), "Lowest fee"), (M("Observed Fee Max"), "Highest fee"),
      (M("Scenario Avg Fee"), "Scenario fee"), (M("Scenario In Range"), "In range (1 = yes)")],
     value_size=18, label_size=10,
     vco_extra={"title": [obj(show=True, text="Extrapolation guard: observed fees with 100+ subscribers", fontSize=11, fontColor=DARK, bold=True)]})
footer(p, "scenario applies the weighted fee line to every cohort subscriber; revenue at risk = extra stops x scenario fee x 12. Indicative, not a forecast.")
pages.append(p)

# 09 Model Quality & Lift ---------------------------------------------------------
p = Page("p09", "Model Quality", "Model Quality & Lift", "How far can we trust each line?")
header(p)
static_headline(p, "Scope: $20 books (page filter). The price line ranks well but forecasts loosely: it separates strong from "
                   "weak months (10.9x out-of-time lift, notebook 08) yet over-predicts levels. Use the lines to rank, not to forecast.", CW)
p.extra = {"filterConfig": {"filters": [f_in(C("Products", "GroupName"), ["BOOK"], "p09g"),
                                        f_in(C("Products", "FullPrice"), [Raw("20M")], "p09f")]}}
kpis(p, [(M("Lift Top vs Bottom Decile"), "Lift, top vs bottom decile"), (M("Price R²"), "Price-line R²"),
         (M("Price RMSE"), "RMSE (units)"), (M("Price MAE"), "MAE (units)"), (M("Price MAPE"), "MAPE")])
chart(p, "decile", "clusteredColumnChart", X0, GRID_Y, LEFT_W, HALF_H, "Actual vs expected units by expected-value decile (live)",
      {"Category": [proj(C("Decile", "Decile"), "Decile")],
       "Y": [proj(M("Decile Actual Units"), "Actual"), proj(M("Decile Expected Units"), "Expected")]},
      sort=[(C("Decile", "Decile"), ASC)], legend=True,
      colors=[(M("Decile Actual Units"), RED), (M("Decile Expected Units"), MID)])
chart(p, "oot", "clusteredColumnChart", X0, LOW_Y, LEFT_W, HALF_H, "Out-of-time lift: 2015-16 months scored by the earlier line",
      bfq(), filters=bf("quality_lift_out_of_time", ["actual", "predicted"], key="p09o"), sort=ITEM_ASC, legend=True,
      objects=series_colors({"actual": RED, "predicted": MID}),
      sub="Notebook 08")
table(p, "score", RIGHT_X, GRID_Y, RIGHT_W, HALF_H, "Scorecard: in-sample vs out-of-sample fit",
      {"Rows": [proj(C("BF Results", "Item"), "Model")], "Columns": [proj(C("BF Results", "Series"), "Sample")],
       "Values": [proj(M("Result Value"), "Fit")]},
      filters=bf("quality_scorecard", key="p09s"), vtype="pivotTable",
      objects={"subTotals": [obj(rowSubtotals=False, columnSubtotals=False)]})
table(p, "diag", RIGHT_X, LOW_Y, RIGHT_W, HALF_H, "Assumption diagnostics (p-values, influence share)",
      {"Rows": [proj(C("BF Results", "Item"), "Model")], "Columns": [proj(C("BF Results", "Series"), "Diagnostic")],
       "Values": [proj(M("Result Value"), "Value")]},
      filters=bf("quality_diagnostics", key="p09d"), vtype="pivotTable",
      objects={"subTotals": [obj(rowSubtotals=False, columnSubtotals=False)]})
footer(p, "deciles by NTILE(10) on expected units; out-of-time test trains on earlier months and scores later ones; DAX validated on 59,816 of 59,816 cells.")
pages.append(p)

# 10 Zip Detail (drill-through) ---------------------------------------------------
p = Page("p10", "Zip Detail", "Zip Detail", "What is the profile of this market, and how far is it from its potential?", hidden=True)
header(p)
p.visuals = [v for v in p.visuals if v["visual"]["visualType"] != "pageNavigator"]
p.add("back", "actionButton", W - 16 - 120, 10, 120, 36,
      objects={"text": [obj(show=True), obj("default", text="< Back", fontSize=10, fontColor=RED, horizontalAlignment="center")],
               "icon": [obj(show=False)],
               "fill": [obj(show=True), obj("default", fillColor=WHITE, transparency=0)],
               "outline": [obj(show=False)],
               "shape": [obj(tileShape="rectangleRounded", roundEdge=4)]},
      vco={"background": [obj(show=False)], "border": [obj(show=False)],
           "visualLink": [obj(show=True, type="Back")]},
      extra={"drillFilterOtherVisuals": True})
p.visuals[-1]["howCreated"] = "InsertVisualButton"
table(p, "profile", X0, 64, CW, 112, "Census profile",
      [(C("ZipCensus", "zcta5"), "Zip"), (C("ZipCensus", "ZIPName"), "Name"), (C("ZipCensus", "County"), "County"),
       (C("ZipCensus", "Stab"), "State"), (C("Zip Analytics", "Tier"), "Tier"), (C("Zip Analytics", "Potential Rank"), "Potential rank"),
       (C("ZipCensus", "TotHHs"), "Households"), (C("ZipCensus", "MedianHHInc"), "Median HH income"),
       (C("ZipCensus", "pctBachelorsormore"), "% bachelor's+"), (C("ZipCensus", "pctNumHHPubAssist"), "% public assistance"),
       (C("ZipCensus", "MedianAge"), "Median age")])
kpis(p, [(M("Orders per 1,000 HH"), "Orders per 1,000 HH"), (M("Zip Expected Orders (Model)"), "Expected orders"),
         (M("Zip Actual Orders (Scored)"), "Actual orders"), (M("Zip Potential Orders (Model)"), "Potential orders"),
         (M("Zip Actual vs Expected"), "Actual vs expected"), (M("Revenue"), "Revenue")])
chart(p, "ave", "clusteredColumnChart", X0, GRID_Y, 400, GRID_H, "Actual vs expected all-time orders",
      {"Category": [proj(C("ZipCensus", "zcta5"), "Zip")],
       "Y": [proj(M("Zip Actual Orders (Scored)"), "Actual"), proj(M("Zip Expected Orders (Model)"), "Expected")]},
      legend=True, labels=True, colors=[(M("Zip Actual Orders (Scored)"), RED), (M("Zip Expected Orders (Model)"), MID)])
chart(p, "years", "clusteredColumnChart", X0 + 408, GRID_Y, 420, GRID_H, "Orders by year",
      {"Category": [proj(C("Calendar", "Year"), "Year")], "Y": [proj(M("Orders"), "Orders")]},
      sort=[(C("Calendar", "Year"), ASC)])
chart(p, "groups", "clusteredBarChart", X0 + 836, GRID_Y, CW - 836, GRID_H, "Units by product group",
      {"Category": [proj(C("Products", "GroupName"), "Product group")], "Y": [proj(M("Units Sold"), "Units")]},
      sort=[(M("Units Sold"), DESC)], labels=True)
footer(p, "drill-through from the Market Potential target list; expected orders from the Poisson scoring model (notebook 05).")
DRILL = C("ZipCensus", "zcta5")
fname = "Filter" + hexid("drill", "zcta5")
p.extra = {
    "filterConfig": {"filters": [{"name": fname, "field": DRILL, "type": "Categorical", "howCreated": "Drillthrough"}]},
    "pageBinding": {"name": "Pod", "type": "Drillthrough",
                    "parameters": [{"name": "Param_" + fname, "boundFilter": fname, "fieldExpr": DRILL}]},
}
pages.append(p)

# 11 Glossary & Method ----------------------------------------------------------
p = Page("p11", "Glossary & Method", "Glossary & Method", "How were these numbers built, and what do the terms mean?")
header(p)
TERMS = [
    ("Best-fit line (OLS)", "The straight line that minimises the squared vertical distances between the points and the line."),
    ("Weighted line (WLS)", "A best-fit line where each point counts in proportion to its size (for example subscribers per fee group)."),
    ("Slope", "Change in the outcome for one unit more of the driver (for example stop-rate points per $10 of fee)."),
    ("R²", "Share of the variation in the outcome that the line explains: 0 = none, 1 = all."),
    ("Correlation r", "Strength and direction of a straight-line relationship, from -1 to +1."),
    ("Residual", "Actual minus the value on the line; negative = below expectation (for example under-penetrated)."),
    ("Elasticity", "% change in units for a 1% change in price; below -1 means demand is price-sensitive."),
    ("Penetration", "Orders per census household in a zip."),
    ("Potential orders", "Expected minus actual orders where a zip is below its census-based expectation."),
    ("Wilson interval", "A 95% range for a rate that stays sensible for small groups."),
    ("Empirical Bayes (EB)", "Shrinks rates from small groups towards the overall rate, so noise is not mistaken for signal."),
    ("Odds ratio", "Multiplier on the odds of stopping for a $10 higher fee, holding market, channel and plan fixed."),
    ("Lift", "Average actual outcome in the top decile of predictions divided by the bottom decile."),
    ("Out of time", "The model is fitted on earlier data and tested on later data it never saw."),
]
paras = [([("Glossary", 13, DARK, True)], "left")]
for t, d in TERMS:
    paras.append(([(t + ": ", 9, DARK, True), (d, 9, GREY, False)], "left"))
p.add("gloss_bg", "shape", X0, 100, LEFT_W, 588,
      objects={"shape": [obj(tileShape="rectangle")], "fill": [obj("default", fillColor=WHITE, transparency=0)],
               "outline": [obj(show=False), obj("default", show=False, weight=0, lineColor=WHITE)]}, vco=no_chrome())
textbox(p, "glossary", X0 + 12, 108, LEFT_W - 24, 572, paras)
method = [([("Method and data", 13, DARK, True)], "left"),
          ([("Data: ", 9, DARK, True), ("offline extracts of the source database (_Data\\raw), reconciled to Power BI by row counts and totals.", 9, GREY, False)], "left"),
          ([("Validation: ", 9, DARK, True), ("every DAX measure re-implemented in Python; 59,816 of 59,816 cells agree across 34 grains.", 9, GREY, False)], "left"),
          ([("Notebooks: ", 9, DARK, True), ("nine reproducible notebooks; decision rules fixed before the analysis; effect sizes over p-values; out-of-time checks.", 9, GREY, False)], "left"),
          ([("Python results: ", 9, DARK, True), ("imported from _PythonNotebook\\outputs through the PythonOutputsFolder parameter.", 9, GREY, False)], "left")]
p.add("method_bg", "shape", RIGHT_X, 100, RIGHT_W, 176,
      objects={"shape": [obj(tileShape="rectangle")], "fill": [obj("default", fillColor=WHITE, transparency=0)],
               "outline": [obj(show=False), obj("default", show=False, weight=0, lineColor=WHITE)]}, vco=no_chrome())
textbox(p, "method_text", RIGHT_X + 12, 108, RIGHT_W - 24, 160, method)
table(p, "rules", RIGHT_X, 284, RIGHT_W, 404, "Decision rules and caveats",
      [(C("BF Test Results", "ID"), "ID"), (C("BF Test Results", "Decision Rule"), "Decision rule"),
       (C("BF Test Results", "Verdict"), "Verdict"), (C("BF Test Results", "Caveat"), "Caveat")],
      sort=[(C("BF Test Results", "ID"), ASC)], objects=verdict_colour, widths=[36, 250, 90, 200])
footer(p, "see the solution plan and documentation in _doc for the full specification.")
pages.append(p)


# ---------------------------------------------------------------- theme
def theme():
    tc = lambda c: {"solid": {"color": c}}
    return {
        "name": THEME_FILE,
        "dataColors": DATA_COLORS,
        "foreground": DARK, "foregroundNeutralSecondary": GREY, "foregroundNeutralTertiary": MID,
        "background": WHITE, "backgroundLight": "#F7F7F7", "backgroundNeutral": LIGHT,
        "tableAccent": RED,
        "good": TEAL, "neutral": "#C77700", "bad": RED,
        "maximum": RED, "center": "#F2B8B8", "minimum": "#FDF2F2", "null": MID,
        "hyperlink": TEAL, "visitedHyperlink": "#005A6B",
        "textClasses": {
            "callout": {"fontSize": 20, "fontFace": "Segoe UI Semibold", "color": DARK},
            "title": {"fontSize": 11, "fontFace": "Segoe UI Semibold", "color": DARK},
            "header": {"fontSize": 10, "fontFace": "Segoe UI Semibold", "color": DARK},
            "label": {"fontSize": 9, "fontFace": "Segoe UI", "color": GREY},
        },
        "visualStyles": {
            "*": {"*": {
                "background": [{"show": True, "color": tc(WHITE), "transparency": 0}],
                "border": [{"show": True, "color": tc(LIGHT), "radius": 4, "width": 1}],
                "dropShadow": [{"show": False}],
                "title": [{"show": True, "fontFamily": "Segoe UI Semibold", "fontSize": 11, "fontColor": tc(DARK)}],
                "padding": [{"top": 6, "bottom": 6, "left": 8, "right": 8}],
                "categoryAxis": [{"labelColor": tc(GREY), "fontSize": 9, "titleFontSize": 9, "titleColor": tc(GREY), "gridlineShow": False}],
                "valueAxis": [{"labelColor": tc(GREY), "fontSize": 9, "titleFontSize": 9, "titleColor": tc(GREY),
                               "gridlineColor": tc("#EEEEEE"), "gridlineStyle": "dotted"}],
                "legend": [{"fontSize": 9, "labelColor": tc(GREY), "position": "Top"}],
                "labels": [{"fontSize": 8, "color": tc(DARK)}],
            }},
            "page": {"*": {
                "background": [{"color": tc(PAGE_BG), "transparency": 0}],
                "outspace": [{"color": tc(PAGE_BG), "transparency": 0}],
            }},
            "tableEx": {"*": {
                "columnHeaders": [{"fontColor": tc(WHITE), "backColor": tc(GREY), "fontSize": 9, "bold": True}],
                "values": [{"fontSize": 9, "fontColorPrimary": tc(DARK), "backColorPrimary": tc(WHITE),
                            "fontColorSecondary": tc(DARK), "backColorSecondary": tc("#F7F7F7")}],
                "grid": [{"gridHorizontal": True, "gridHorizontalColor": tc(LIGHT), "rowPadding": 3}],
                "total": [{"fontSize": 9}],
            }},
            "pivotTable": {"*": {
                "columnHeaders": [{"fontColor": tc(WHITE), "backColor": tc(GREY), "fontSize": 9, "bold": True}],
                "rowHeaders": [{"fontSize": 9, "fontColor": tc(DARK)}],
                "values": [{"fontSize": 9, "fontColorPrimary": tc(DARK), "backColorPrimary": tc(WHITE),
                            "fontColorSecondary": tc(DARK), "backColorSecondary": tc("#F7F7F7")}],
            }},
            "slicer": {"*": {
                "header": [{"fontColor": tc(DARK), "textSize": 10}],
                "items": [{"fontColor": tc(DARK), "textSize": 10}],
            }},
        },
    }


# ---------------------------------------------------------------- write
def write_json(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main():
    pages_dir = DEF / "pages"
    if pages_dir.exists():
        shutil.rmtree(pages_dir)
    for pg in pages:
        pj = {"$schema": PAGE_SCHEMA, "name": pg.name, "displayName": pg.display, "displayOption": "FitToPage",
              "height": H, "width": W}
        if pg.hidden:
            pj["visibility"] = "HiddenInViewMode"
        pj.update(pg.extra)
        write_json(pages_dir / pg.name / "page.json", pj)
        for v in pg.visuals:
            write_json(pages_dir / pg.name / "visuals" / v["name"] / "visual.json", v)
    write_json(pages_dir / "pages.json", {"$schema": PAGES_SCHEMA, "pageOrder": [pg.name for pg in pages],
                                          "activePageName": pages[0].name})
    # theme
    rr = REPORT / "StaticResources" / "RegisteredResources"
    if rr.exists():
        for old in rr.glob(f"{THEME_NAME}-*.json"):
            old.unlink()
    write_json(rr / THEME_FILE, theme())
    rep = json.loads((DEF / "report.json").read_text(encoding="utf-8"))
    base = rep["themeCollection"]["baseTheme"]
    rep["themeCollection"]["customTheme"] = {"name": THEME_FILE, "reportVersionAtImport": base["reportVersionAtImport"],
                                             "type": "RegisteredResources"}
    rep["resourcePackages"] = [rp for rp in rep["resourcePackages"] if rp["type"] != "RegisteredResources"]
    rep["resourcePackages"].append({"name": "RegisteredResources", "type": "RegisteredResources",
                                    "items": [{"name": THEME_FILE, "path": THEME_FILE, "type": "CustomTheme"}]})
    write_json(DEF / "report.json", rep)
    nv = sum(len(pg.visuals) for pg in pages)
    print(f"{len(pages)} pages, {nv} visuals, {len(set(USED))} distinct fields checked against the saved TMDL")
    for pg in pages:
        print(f"  {pg.display:22s} {len(pg.visuals):3d} visuals{'  (hidden, drill-through)' if pg.hidden else ''}")


if __name__ == "__main__":
    main()
