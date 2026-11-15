// Living plan document generator for "The Best-Fit Line" regression solution.
// Re-run after each phase:  node build_plan.js   ->  ..\BestFitLine_Solution_Plan.docx
// Update VERSION, STATUS and DELIVERY_LOG / OPEN_QUESTIONS below as phases progress.
const fs = require("fs");
const path = require("path");
const {
  Document, Packer, Paragraph, TextRun, Table, TableRow, TableCell, WidthType, ShadingType,
  AlignmentType, HeadingLevel, LevelFormat, PageBreak, Header, Footer, PageNumber, BorderStyle,
  TableOfContents, PageOrientation, VerticalAlign,
} = require("docx");

// ---------- living-document metadata ----------
const VERSION = "1.0";
const DATE = "15 November 2026";
const STATUS = "Complete - hand-over accepted (15 Nov 2026)";
const DELIVERY_LOG = [
  ["0.1", "14 Nov 2026", "Steps 1-2", "Project, model and reference review; live model audit; offline data profile; baseline regressions reproduced in Python and DAX; plan drafted.", "Approved with defaults (14 Nov 2026)"],
  ["0.2", "14 Nov 2026", "Phase 1", "Backup; Temp\\ removed; data manifest rebuilt; auto date tables removed; ZipCensus 666→25 columns; 9 relationships; 3 calculated columns; 6 helper tables; 98 measures in 10 folders; tested at day, DOW, month, year, market, fee-group, state, zip, decile and scenario grains.", "Done; TMDL verified on disk"],
  ["0.3", "14 Nov 2026", "Phase 2", "DAX validation: TMDL-parsed catalogue; 26 grains queried from the live model with a SHA-256 manifest; offline pipeline; Python engine for all 98 measures; 56,716 of 56,716 cells reconciled at 1e-9; audit results exported.", "Done; D1 approved"],
  ["0.3a", "14 Nov 2026", "D1", "Price Slope, Intercept, R², SE and Elasticity return BLANK unless the monthly average price varies; references regenerated; 56,712 of 56,712 cells re-validated.", "Applied; saved and re-validated (56,712 cells)"],
  ["0.4", "14 Nov 2026", "Phase 3", "Nine notebooks (data preparation, cross-checks, demand, relationships, penetration, price, fee, model quality, exports); shared library bflib; 22 figures; 6 Power BI exports; clean run from raw data with zero errors and zero warnings; hypotheses H1-H9 decided.", "Done; approved"],
  ["0.5", "15 Nov 2026", "Phase 4", "Python outputs imported through the PythonOutputsFolder parameter (5 tables); two 1:1 bidirectional relationships; 16 measures (114 in total); Power BI reconciled to Python; validation extended to 34 grains with zero failures.", "Done; approved"],
  ["0.6", "15 Nov 2026", "Phase 5", "Leadership report generated from _staging\\build_report.py: 11 pages (10 in the navigator plus the Zip Detail drill-through), CorporateRed theme, 112 model fields checked against the saved TMDL; PBIR validation 0 errors, 0 warnings; every page rendered in Desktop and reviewed.", "Done; approved"],
  ["0.7", "15 Nov 2026", "Phase 6", "Master documentation BestFitLine_Solution_Documentation (.docx and .pdf, 61 pages): executive overview, methodology review, architecture and data model, report walkthrough, Python findings with 22 figures, recommendations, operations; dictionaries of 114 measures and 150 columns parsed from the saved TMDL; contents, figure and table lists updated in Word.", "Done; approved"],
  ["1.0", "15 Nov 2026", "Phase 7", "Hand-over runbook (README.md: deliverables, folder map, environment, maintenance table, lessons learned); decision-science report for senior management (BestFitLine_Decision_Science_Report, Word and PDF) with 47 individual report visuals, a model view of the semantic model and a profile with data preview for each dataset; documentation generators brought under version control.", "Done; hand-over accepted"],
];

// ---------- theme ----------
const RED = "E60000", DARK = "333333", GREY = "4A4D4E", MID = "7E7E7E", LIGHT = "F2F2F2", TEAL = "007C92", WHITE = "FFFFFF";
const FONT = "Arial";
const PAGE_W = 11906, MARGIN = 1134, CONTENT_W = PAGE_W - 2 * MARGIN; // A4, 2 cm margins -> 9638 DXA

// ---------- helpers ----------
const run = (t, o = {}) => new TextRun({ text: t, font: FONT, ...o });
function rich(text, o = {}) { // **bold** support
  const parts = text.split(/(\*\*[^*]+\*\*)/g).filter(Boolean);
  return parts.map(s => s.startsWith("**") ? run(s.slice(2, -2), { bold: true, ...o }) : run(s, o));
}
const P = (text, o = {}) => new Paragraph({ children: rich(text, o.run || {}), spacing: { after: 120, line: 276 }, alignment: o.align, ...(o.para || {}) });
const H1 = t => new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run(t)], pageBreakBefore: true });
const H2 = t => new Paragraph({ heading: HeadingLevel.HEADING_2, children: [run(t)] });
const H3 = t => new Paragraph({ heading: HeadingLevel.HEADING_3, children: [run(t)] });
const B = (text, lvl = 0) => new Paragraph({ numbering: { reference: "bullets", level: lvl }, children: rich(text), spacing: { after: 60, line: 264 } });
const N = (text) => new Paragraph({ numbering: { reference: "numbers", level: 0 }, children: rich(text), spacing: { after: 60, line: 264 } });
const callout = (title, text, color = TEAL) => new Table({
  width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: [CONTENT_W],
  rows: [new TableRow({ children: [new TableCell({
    width: { size: CONTENT_W, type: WidthType.DXA },
    shading: { type: ShadingType.CLEAR, fill: LIGHT, color: "auto" },
    borders: { left: { style: BorderStyle.SINGLE, size: 24, color }, top: { style: BorderStyle.NONE, size: 0, color: WHITE }, bottom: { style: BorderStyle.NONE, size: 0, color: WHITE }, right: { style: BorderStyle.NONE, size: 0, color: WHITE } },
    margins: { top: 120, bottom: 120, left: 200, right: 200 },
    children: [new Paragraph({ children: [run(title, { bold: true, color, size: 20 })], spacing: { after: 60 } }),
      ...[].concat(text).map(t => new Paragraph({ children: rich(t, { size: 19, color: DARK }), spacing: { after: 60 } }))],
  })] })],
});
const gap = () => new Paragraph({ children: [run("")], spacing: { after: 80 } });

function table(headers, rows, weights, o = {}) {
  const total = weights.reduce((a, b) => a + b, 0);
  const widths = weights.map(w => Math.floor(CONTENT_W * w / total));
  widths[widths.length - 1] += CONTENT_W - widths.reduce((a, b) => a + b, 0);
  const border = { style: BorderStyle.SINGLE, size: 4, color: "D0D0D0" };
  const borders = { top: border, bottom: border, left: border, right: border };
  const sz = o.size || 16;
  const cell = (t, i, hdr, ri) => new TableCell({
    width: { size: widths[i], type: WidthType.DXA }, borders, verticalAlign: VerticalAlign.TOP,
    shading: { type: ShadingType.CLEAR, color: "auto", fill: hdr ? (o.hdrFill || RED) : (ri % 2 ? "FAFAFA" : WHITE) },
    margins: { top: 50, bottom: 50, left: 80, right: 80 },
    children: String(t).split("\n").map(line => new Paragraph({ children: rich(line, { size: sz, color: hdr ? WHITE : DARK, bold: hdr || undefined }), spacing: { after: 0 } })),
  });
  return new Table({
    width: { size: CONTENT_W, type: WidthType.DXA }, columnWidths: widths,
    rows: [new TableRow({ tableHeader: true, children: headers.map((h, i) => cell(h, i, true, 0)) }),
      ...rows.map((r, ri) => new TableRow({ cantSplit: true, children: r.map((c, i) => cell(c, i, false, ri)) }))],
  });
}
const caption = t => new Paragraph({ children: [run(t, { italics: true, size: 16, color: MID })], spacing: { before: 60, after: 200 } });

// =====================================================================
// CONTENT
// =====================================================================
const body = [];
const add = (...x) => body.push(...x);

// ---------- Cover ----------
const cover = [
  new Paragraph({ children: [run("")], spacing: { before: 1800 } }),
  new Paragraph({ children: [run("SOLUTION REVIEW & IMPLEMENTATION PLAN", { color: RED, bold: true, size: 22 })], spacing: { after: 200 } }),
  new Paragraph({ children: [run("The Best-Fit Line", { bold: true, size: 64, color: DARK })], spacing: { after: 80 } }),
  new Paragraph({ children: [run("Linear Regression Models as a Decision Tool", { size: 36, color: GREY })], spacing: { after: 400 },
    border: { bottom: { style: BorderStyle.SINGLE, size: 24, color: RED, space: 12 } } }),
  new Paragraph({ children: [run("Power BI semantic model and report  |  Python analytics notebooks  |  DAX validation", { size: 22, color: GREY })], spacing: { after: 600 } }),
  table(["Item", "Detail"], [
    ["Document", "Living review and implementation plan (single source of truth for all phases)"],
    ["Version", `${VERSION}  —  ${DATE}`],
    ["Status", STATUS],
    ["Scope of this version", "All phases delivered: plan, model foundations, DAX validation, Python notebooks, integration, leadership report, documentation and hand-over. See the delivery log (Section 7.4) and the phase records (Section 9)."],
    ["Decision requested", "None. Hand-over accepted on 15 Nov 2026; future changes follow the maintenance rules in README.md."],
  ], [1, 3], { hdrFill: GREY, size: 18 }),
  new Paragraph({ children: [new PageBreak()] }),
  new Paragraph({ children: [run("Contents", { bold: true, size: 32, color: DARK })], spacing: { after: 200 } }),
  new TableOfContents("Contents", { hyperlink: true, headingStyleRange: "1-2" }),
  P("If the contents list is empty, right-click it in Word and choose Update Field.", { run: { italics: true, size: 16, color: MID } }),
];

// ---------- Plan at a glance ----------
add(new Paragraph({ heading: HeadingLevel.HEADING_1, children: [run("Plan at a Glance")] }));
add(P("This solution turns the simplest model in analytics — a straight best-fit line — into a governed decision tool. It answers four management questions on the project's own data: **when** demand arrives, **where** the untapped markets are, **how** price moves volume, and **what** a monthly fee does to first-year customer retention. Every regression is reproduced three ways (Power BI DAX, Python, and the reference SQL arithmetic) so that the numbers on the board report can be trusted."));
add(table(["Dimension", "Plan"], [
  ["Decisions supported", "1) Campaign and capacity timing (daily demand rhythm)\n2) Geographic expansion and targeting (zip-code penetration potential)\n3) Discount and price-point policy (price-volume elasticity)\n4) Fee setting for retention (weighted fee vs first-year stop regression)"],
  ["Data", "Offline extracts in _Data\\raw (9 TSV files, 450 MB). Subscribers 5.07 m rows; Orders 192,983; OrderLines 286,017; ZipCensus 32,989 zips; Products 4,040. No database connection is used."],
  ["Tools", "Power BI (PBIP/TMDL/PBIR) for the governed KPI layer and board report; Python 3.12 (pandas, statsmodels, scikit-learn) for modelling, diagnostics and validation."],
  ["Phases", "1 Model foundations  →  2 DAX validation  →  3 Python notebooks  →  4 Integrate Python results  →  5 Leadership report  →  6 Documentation  →  7 Hand-over, plus a decision-science walkthrough (Word and PDF)."],
  ["Constraints", "Strict phase gates with approval; backup before every change; sort keys in Power Query; corporate-red theme without brand names or logos; offline data only."],
  ["Baseline evidence", "Chapter results already reproduced on this data (Section 2.4); DAX LINESTX and Python agree to 15 decimal places on the first test case."],
], [1, 4], { size: 17 }));

// ---------- 1 Solution overview ----------
add(H1("1. Solution Overview"));
add(H2("1.1 Introduction"));
add(P("Linear regression fits the line that minimises the squared distance between observed and predicted values. It is transparent, cheap to compute, and explainable to a non-technical audience — which is exactly why it is so often misused. A line can be drawn through any cloud of points; whether it should guide a decision depends on its strength (R²), its shape (is the relationship really straight?), its weighting (does every point deserve the same vote?) and whether it holds on data it has not seen."));
add(P("The reference material (Chapter 12, 'The Best-Fit Line', twelve SQL code patterns) explores these ideas with Excel trend lines, LINEST and hand-written SQL. This solution industrialises them: the same analyses become governed Power BI measures, rigorous Python notebooks with diagnostics and validation, and a board report that says what to do."));
add(H2("1.2 Business problem"));
add(P("Management currently has a raw semantic model with no measures, no relationships between the commercial and census data, and a blank report. Decisions on campaign timing, market expansion, discounting and fee setting are therefore made without quantified relationships, and without any guard against the classic regression traps: weak fits presented as laws, small groups distorting averages, and extrapolation beyond the data."));
add(H2("1.3 Goal and objectives"));
add(P("**Goal:** a validated, board-level regression decision tool that quantifies the four key relationships, states how much each can be trusted, and converts them into actions."));
[
  "**O1 Demand rhythm** — quantify the weekly and seasonal pattern in subscriber starts and expose the trend with moving averages.",
  "**O2 Relationship discipline** — show, on census data, how to tell a real linear relationship from noise (R², residuals, smoothing, rank correlation).",
  "**O3 Market potential** — model zip-code order penetration on income, education and public assistance; rank under-penetrated zips by potential orders.",
  "**O4 Price and volume** — estimate the price-volume slope and elasticity for comparable products and test whether the model ranks months usefully (lift).",
  "**O5 Fee and retention** — estimate the first-year stop rate as a function of monthly fee with correctly weighted regression, and provide a what-if scenario.",
  "**O6 Trust** — prove every DAX measure equals its Python re-implementation (tolerance 1e-9), and validate every predictive model out-of-sample.",
].forEach(t => add(B(t)));
add(H2("1.4 Hypotheses and decision rules"));
add(P("Decision rules are fixed now, before analysis, so that verdicts (Supported / Partly supported / Rejected) cannot be fitted to the results. Effect sizes take precedence over p-values because n is large."));
add(table(["ID", "Pillar", "Hypothesis", "Test and decision rule"], [
  ["H1", "P1 Demand", "Daily subscriber starts follow a weekly cycle, and a 7-day moving average reveals a trend hidden in raw daily counts.", "Negative-binomial GLM with day-of-week terms. Supported if day-of-week explains ≥10% of deviance and peak/trough ratio ≥1.2."],
  ["H2", "P2 Relationships", "In Minnesota zips, the share of college-educated adults is linearly related to the share of households on public assistance.", "OLS + LOWESS + Spearman. Supported if |r| ≥0.30 and R² ≥0.10; Partly if a non-linear monotone pattern with |ρ| ≥0.30; else Rejected."],
  ["H3", "P3 Penetration", "Zip-level order penetration rises with median household income and college education.", "Multiple OLS, standardised β. Supported if both β >0 (95% CI excludes 0), R² ≥0.20 and 5-fold CV R² within 0.05 of in-sample."],
  ["H4", "P3 Penetration", "Income and education carry overlapping information, so the second predictor adds little explanatory power.", "VIF and incremental R². Supported if VIF ≥2 and ΔR² from the second predictor <0.05."],
  ["H5", "P4 Price", "For comparable books (full price $20), lower realised monthly price coincides with higher units sold.", "OLS and log-log elasticity with HAC errors and month controls. Supported if slope <0 with CI excluding 0; Partly if negative but CI includes 0."],
  ["H6", "P6 Quality", "Even with a low R², the price model ranks months usefully.", "Decile lift, out-of-time. Supported if top-decile actual ≥1.5× bottom-decile actual and Spearman(pred, actual) ≥0.30 on the holdout."],
  ["H7", "P5 Fee", "Higher initial monthly fee is associated with a higher first-year stop rate, and weighting by group size changes the conclusion.", "WLS vs OLS on fee groups (2004-05 starts). Supported if WLS slope >0 (CI excludes 0) and |R²(WLS) − R²(OLS)| ≥0.10."],
  ["H8", "P5 Fee", "The fee effect survives at subscriber level after controlling for market, channel and rate plan.", "Logistic regression, out-of-time. Supported if fee coefficient keeps its sign (CI excludes 0) and holdout AUC ≥0.60."],
  ["H9", "P3 Penetration", "Under-penetrated zips cluster geographically, so there are addressable target markets.", "Moran's I on penetration residuals. Supported if I >0 with p <0.01 and the top-decile potential zips hold ≥20% of potential orders."],
], [0.5, 1.1, 3, 3.4], { size: 15 }));

// ---------- 2 Review ----------
add(H1("2. Review"));
add(H2("2.1 Existing Power BI project (live audit)"));
add(P("Power BI Desktop was connected live (PBIReport, local Analysis Services instance) and the TMDL/PBIR files on disk were read. Row counts from the live model match the offline extracts exactly."));
add(table(["Table", "Rows (live)", "Columns", "Role and observation"], [
  ["Subscribers", "5,068,035", "10", "Telecom subscriptions 1958–2006. Not related to any other table. Core of P1 and P5."],
  ["ZipCensus", "32,989", "666", "Census attributes per zip (zcta5 unique). Not related. Only ~25 columns are needed; 640 inflate the model."],
  ["Orders", "192,983", "11", "Retail orders Oct-2009 to Sep-2016, revenue 13,708,896.30. Related to Campaigns only."],
  ["OrderLines", "286,017", "8", "Order lines, 435,384 units. Related to Orders and Products."],
  ["Products", "4,040", "6", "8 product groups; 40 zero-price items."],
  ["Customers", "189,559", "4", "Not related to Orders (CustomerId match rate 98.2%)."],
  ["Campaigns", "239", "5", "Related to Orders (100% match). Discount and channel useful as price controls."],
  ["Calendar", "36,890", "27", "1950–2050. Not marked as date table; not related to any fact."],
  ["LocalDateTable × 6 + template", "—", "—", "Auto date/time tables. Redundant once Calendar is the date table."],
], [1.6, 1, 0.8, 4.6], { size: 16 }));
add(gap());
add(table(["Asset", "Finding", "Implication"], [
  ["Measures", "None. All values are implicit column aggregations.", "Build the governed _Measures layer from scratch (Phase 1)."],
  ["Relationships", "3 auto-detected (Orders–Campaigns, OrderLines–Orders, OrderLines–Products) + 6 auto-date links.", "Add Orders–Customers, Orders–ZipCensus, Calendar–Orders/Subscribers."],
  ["Report", "One blank page ('Page 1'), default theme.", "Replace with the leadership report (Phase 5)."],
  ["Currency format", "£ format strings on price columns; source data is US retail (zip codes, states).", "Confirm currency label (open question Q6)."],
  ["Folders", "_PythonNotebook\\ and _DaxValidation\\ do not exist yet.", "Created in Phases 2 and 3."],
  ["Other folders", "Temp\\ is a clone of an unrelated repository; _Data\\telecom_churn_model.csv is not used by the model.", "Proposed for removal / out of scope (Q1, Q12)."],
  ["Data manifest", "_Data\\raw\\_manifest.csv lists only 2 of 9 files.", "Regenerate offline with row counts and SHA-256 (Phase 1)."],
], [1.1, 2.6, 2.3], { size: 16 }));

add(H2("2.2 Offline data profile"));
add(table(["Dataset", "Profile highlights"], [
  ["Subscribers", "Starts 1958-01-02 to 2006-12-28; stops 2004-01-01 to 2006-12-28. Active 2,390,959; stop types V 1.87 m, I 0.79 m, M 15.5 k. 51 distinct monthly fees (0–360; median 35). Markets Gotham/Metropolis/Smallville; channels Dealer/Store/Mail/Chain; rate plans Bottom/Middle/Top. 2004 starts: 1,112,707 over 366 days. 2004–05 cohort: 2,405,526 in 33 fee groups (17 with ≥100 subscribers)."],
  ["ZipCensus", "32,989 zips, 51 states incl. DC; Minnesota 885 (879 with both education and assistance values). Null rates: education 1.1%, public assistance 1.8%, income 0%."],
  ["Orders × ZipCensus", "96.6% of orders match a census zip; 15,593 zips have orders; 10,175 zips have ≥1,000 households and ≥1 order (chapter universe). Penetration median 0.07%, mean 0.24%, max 10.2% (heavy right skew)."],
  ["Orders × Products", "397 group/price cells with full price >0. BOOK at full price $20: 3,201 lines across 76 months."],
  ["telecom_churn_model.csv", "7,043 customers, churn rate 26.5%. Different domain; not in the model (see Q1)."],
], [1.3, 5], { size: 16 }));

add(H2("2.3 Reference library: twelve code patterns and how they apply"));
add(table(["Pattern", "Technique in the reference", "Applied in this solution", "Note"], [
  ["CP1", "Daily 2004 starts for a 7-day moving average", "P1 demand rhythm: MA, day-of-week index, count GLM", "Use a sargable date range; compute MA after daily aggregation."],
  ["CP2", "MN education vs public assistance scatter", "P2 relationship page; state selector generalises to all states", "Moving average must be ordered by X, not zip."],
  ["CP3", "OLS by sufficient statistics (Sx, Sy, Sxx, Sxy, Syy)", "Regression engine in DAX (LINESTX + sufficient-stat cross-check) and Python", "Low R² expected — a lesson, not a failure."],
  ["CP4", "Price-frequency by product group", "P4 price map (log-log), outlier scan", "Exclude zero-price items."],
  ["CP5", "Monthly avg price vs units for $20 books", "P4 slope and elasticity with controls", "Promotions and seasonality confound price."],
  ["CP6", "Decile comparison of actual vs expected", "P6 lift and calibration", "Source GROUP BY is malformed; intended GROUP BY exp_decile."],
  ["CP7/8/10", "Fee-group stop rate and size (bubble chart)", "P5 fee page with Wilson intervals", "Same extract reused — materialise once."],
  ["CP9", "Weighted regression by group size", "P5 WLS vs OLS comparison, what-if", "Uses tenure <364 and no StopType test — aligned to one definition (Q4)."],
  ["CP11", "Zip penetration modelling table", "P3 penetration and potential", "Conditional on ≥1 order; add zero-order zips as sensitivity (Q8)."],
  ["CP12", "Two-variable regression by matrix algebra", "P3 multiple regression, standardised β, VIF, ridge", "Replicate in Python as a cross-check; scale predictors."],
], [0.7, 2, 2.2, 2.1], { size: 15 }));

add(H2("2.4 Baseline reproduction on this data"));
add(P("Before planning, the core chapter analyses were re-run offline in Python against _Data\\raw. They confirm the data supports every pillar, and they already show the central lesson of the chapter."));
add(table(["Analysis", "n", "Slope (β1)", "Intercept (β0)", "R²", "Reading"], [
  ["MN education → public assistance (CP3)", "879", "−0.0195", "0.0332", "0.005", "No useful straight line (Pearson −0.07, Spearman −0.02). DAX LINESTX gives identical values."],
  ["$20 books: monthly avg price → units (CP5)", "76 months", "−5.68 units per $1", "147.9", "0.110", "Negative as expected, weak fit; needs controls and lift test."],
  ["Fee → first-year stop rate, unweighted groups", "33 groups", "+0.00012", "0.487", "0.001", "Tiny and odd-sized groups dominate; looks like no relationship."],
  ["Fee → first-year stop rate, weighted (CP9)", "2.41 m subs", "+0.00274 per $1", "0.165", "0.329", "Weighting reveals a clear positive relationship: +2.7 pts stop rate per $10 fee."],
  ["Penetration ~ median income (CP11)", "10,175 zips", "1.06e-7", "−0.0041", "0.251", "Income alone explains a quarter of penetration variance."],
  ["Penetration ~ % bachelor's or more", "10,175", "0.0169", "−0.0031", "0.273", "Education slightly stronger than income."],
  ["Penetration ~ % public assistance", "10,175", "−0.0466", "0.0036", "0.036", "Weak negative."],
  ["Penetration ~ income + education (CP12)", "10,175", "5.4e-8; 0.0108", "−0.0045", "0.304", "Second predictor adds only +0.03 R²: income–education r = 0.73 (collinearity)."],
], [2.2, 0.8, 1.1, 0.9, 0.6, 2.6], { size: 15 }));
add(caption("Table 2.4 — Baseline results computed from the offline extracts (Python 3.12). First-year stop = tenure <365 days and a stop type recorded; 2004–2005 starts."));
add(callout("What the baseline already tells management", [
  "The same fee data says 'no relationship' (R² 0.001) or 'clear relationship' (R² 0.33) depending only on whether each fee group is weighted by its customers. Getting the method right changes the decision.",
  "Strong-looking correlates (education and income) overlap heavily, so they should not be read as independent levers.",
]));

add(H2("2.5 Gaps the solution closes"));
[
  "No KPI layer: no measures, folders, descriptions or format strings.",
  "Fragmented model: census, subscribers and calendar are islands; auto date tables add clutter.",
  "No regression capability in the report: no fitted lines, R², residuals, weighting or lift.",
  "No validation: no proof that report numbers equal an independent computation.",
  "No decision framing: no target lists, thresholds or scenarios.",
].forEach(t => add(B(t)));

// ---------- 3 Methodology ----------
add(H1("3. Methodology"));
add(H2("3.1 Analytical pillars"));
add(table(["Pillar", "Business question", "Data", "Decision informed"], [
  ["P1 Demand Rhythm", "When do customers start, and what is the underlying trend?", "Subscribers (StartDate), Calendar", "Campaign timing, call-centre and dealer capacity"],
  ["P2 Relationship Discipline", "Is an apparent relationship real and straight?", "ZipCensus", "Which socio-economic signals are safe to use for targeting"],
  ["P3 Market Penetration & Potential", "Which markets under-buy relative to their profile?", "Orders, ZipCensus", "Geographic expansion and targeted marketing lists"],
  ["P4 Price & Volume", "How much volume does a price cut buy?", "Orders, OrderLines, Products, Campaigns", "Discount depth and price-point policy"],
  ["P5 Fee & Retention", "How does the monthly fee change first-year stops?", "Subscribers", "Fee setting, retention offers, revenue-at-risk"],
  ["P6 Model Quality & Governance", "How far can each line be trusted?", "Outputs of P1–P5", "Whether to act, and with what confidence"],
], [1.4, 2, 1.6, 2], { size: 16 }));

add(H2("3.2 Analytics techniques catalogue"));
add(P("Tool: **PBI** = DAX measure or visual; **Py** = Python notebook; **Both** = computed in Python and surfaced or recomputed in Power BI. Priority: **H** = core to the decision, **M** = strengthens confidence, **L** = optional extension."));
add(table(["ID", "Pillar", "Technique", "Purpose", "Data needed", "Tool", "Pri."], [
  ["T01", "P1", "Daily starts with 7/14/28-day moving averages (CP1)", "Expose trend under weekday noise", "Subscribers.StartDate", "Both", "H"],
  ["T02", "P1", "Day-of-week and month seasonality index", "Quantify weekly cycle", "Starts × Calendar", "Both", "H"],
  ["T03", "P1", "Poisson / negative-binomial regression with DOW, month, holidays", "Test H1; expected starts per day", "Daily starts, Calendar holidays", "Py", "M"],
  ["T04", "P1", "STL decomposition and change-point detection", "Separate trend; flag shocks", "Daily starts", "Py", "L"],
  ["T05", "P2", "Scatter + OLS by sufficient statistics (CP2/3)", "Slope, intercept, R² for any state", "ZipCensus", "Both", "H"],
  ["T06", "P2", "Moving average sorted by X; LOWESS smoother", "Reveal non-linear shape", "ZipCensus", "Both", "H"],
  ["T07", "P2", "Pearson vs Spearman; slope t-test and CI", "Test H2 with effect size", "ZipCensus", "Py", "H"],
  ["T08", "P2", "Decile binning of X with median Y", "Simple robust shape check", "ZipCensus", "Both", "M"],
  ["T09", "P2", "Robust (Huber) and spline / piecewise regression", "Reduce outlier influence; allow bends", "ZipCensus", "Py", "M"],
  ["T10", "P3", "Penetration modelling table (CP11), with and without zero-order zips", "Consistent unit of analysis", "Orders, ZipCensus", "Both", "H"],
  ["T11", "P3", "One-variable regressions per predictor", "Compare single drivers", "Penetration table", "Both", "H"],
  ["T12", "P3", "Two-variable regression by matrix algebra (CP12) + statsmodels", "Replicate and cross-check", "Penetration table", "Both", "H"],
  ["T13", "P3", "Standardised coefficients, correlation matrix, VIF", "Test H3/H4; compare drivers fairly", "Penetration table", "Py", "H"],
  ["T14", "P3", "Ridge / lasso / PCR and forward selection on a wider census set; 5-fold CV", "Stable, generalisable model", "ZipCensus (≈25 cols)", "Py", "M"],
  ["T15", "P3", "Expected orders, residual and potential per zip; Moran's I", "Target list; test H9", "Model + lat/long", "Both", "H"],
  ["T16", "P4", "Price-frequency map by product group, log-log (CP4)", "Where volume sits by price", "OrderLines, Products", "Both", "M"],
  ["T17", "P4", "Monthly price-volume OLS and log-log elasticity (CP5)", "Test H5", "$20 books by month", "Both", "H"],
  ["T18", "P4", "Controls for trend, month and campaign discount; HAC errors", "Separate price from promotion/season", "+ Campaigns", "Py", "M"],
  ["T19", "P6", "Decile lift and calibration chart (CP6)", "Test H6; ranking value", "Scored months", "Both", "H"],
  ["T20", "P6", "Out-of-time and rolling-origin validation", "Honest predictive accuracy", "All models", "Py", "H"],
  ["T21", "P6", "Residual diagnostics: residual vs fitted, Q-Q, Breusch–Pagan, Cook's distance", "Assumption gate", "All OLS models", "Py", "H"],
  ["T22", "P5", "Fee-group bubble chart with Wilson intervals (CP7/8/10)", "Show size and uncertainty", "Subscribers 2004–05", "Both", "H"],
  ["T23", "P5", "WLS vs OLS on fee groups (CP9)", "Test H7; correct weighting", "Fee groups", "Both", "H"],
  ["T24", "P5", "Minimum-support sensitivity, empirical-Bayes smoothing, bootstrap CI", "Robustness of the fee slope", "Fee groups", "Py", "M"],
  ["T25", "P5", "Subscriber-level logistic regression (fee, market, channel, rate plan)", "Test H8", "Subscribers", "Py", "H"],
  ["T26", "P5", "Fee what-if scenario (within observed range)", "Expected stops and revenue at risk", "WLS model", "Both", "H"],
  ["T27", "P5", "Kaplan–Meier by fee band", "Time-to-stop cross-check", "Subscribers", "Py", "L"],
  ["T28", "P6", "Three-way regression cross-check: DAX LINESTX = sufficient statistics = statsmodels", "Prove the engine", "All regressions", "Both", "H"],
], [0.45, 0.45, 2.4, 1.6, 1.3, 0.55, 0.45], { size: 14 }));

add(H2("3.3 How each analysis is run"));
add(table(["Standard", "Rule"], [
  ["Unit of analysis", "Stated per technique: day (P1), zip (P2/P3), month (P4), fee group and subscriber (P5)."],
  ["Definitions", "First-year stop = Tenure <365 and StopType not blank, cohort StartDate 2004-01-01 to 2005-12-31 (one definition across all patterns). Penetration = orders ÷ households, zips with ≥1,000 households."],
  ["Assumption gate", "Linearity (LOWESS overlay), constant variance (Breusch–Pagan), normality of residuals (Q-Q), influence (Cook's D), collinearity (VIF). If a gate fails: robust errors, transformation, robust or weighted regression."],
  ["Effect sizes", "Slope with 95% CI, R², standardised β, elasticity, lift ratio, odds ratio. Practical materiality judged in business units (orders, stops, $)."],
  ["Multiple testing", "Holm correction across follow-up tests within a notebook."],
  ["Validation", "Out-of-time holdout (last 12 months for P4; 2006 starts for P5 logistic); 5-fold CV for P3."],
  ["Interpolation only", "Fitted lines and scenarios restricted to the observed X range; the report flags out-of-range inputs."],
  ["Reproducibility", "Fixed random seed; shared library functions; every notebook re-runs top to bottom with zero errors."],
], [1.3, 5], { size: 16 }));

// ---------- 4 Analysis & insights ----------
add(H1("4. Analysis & Insights — Proposed Report"));
add(H2("4.1 Page standard"));
[
  "Canvas 1280 × 720; red header band with page title and the business question it answers.",
  "Global slicers (period, market/state, product group as relevant) and a computed headline card that states the decision in one sentence.",
  "KPI card row (3–5 cards), then 4–6 core visuals; method footer with data-as-of date.",
  "Colour: red for alerts and the header only; teal for favourable; colour-blind-safe series palette; single value axis; direct labels for up to 4 series.",
  "Drill-through to zip and fee-group detail; glossary and method page at the end.",
].forEach(t => add(B(t)));
add(H2("4.2 Proposed pages"));
add(table(["#", "Page", "Business question", "Layout (core visuals)", "Techniques"], [
  ["01", "Executive Summary", "What do the four relationships tell us to do?", "Headline; KPI cards (2004 starts, first-year stop rate, fee slope per $10, median penetration, book elasticity); one mini-chart per pillar; hypothesis verdict table", "All"],
  ["02", "Demand Rhythm", "When do customers start?", "Daily starts with 7-day MA line; day-of-week index bars; monthly starts; holiday effect table", "T01–T04"],
  ["03", "Is the Line Real?", "Is this socio-economic relationship strong and straight?", "Scatter with fitted line (state and X/Y selectors); MA-by-X curve; R², r, ρ cards; residual distribution", "T05–T09"],
  ["04", "Market Penetration Drivers", "What drives penetration?", "Penetration vs income and vs education scatters with fits; standardised β bars; single vs multiple R² comparison", "T10–T14"],
  ["05", "Market Potential", "Where are we under-penetrated?", "Map of residuals; ranked target table (expected − actual orders); potential by state; tier slicer", "T15"],
  ["06", "Price & Volume", "How much volume does price buy?", "Monthly price vs units with fit; elasticity card with CI; price-frequency by group (log scale); actual vs expected over time", "T16–T18"],
  ["07", "Fee & First-Year Stops", "Does a higher fee drive early stops?", "Bubble chart (size = subscribers) with OLS and WLS lines; stop rate with Wilson bands; R² unweighted vs weighted; market/channel split", "T22–T25"],
  ["08", "Fee Scenario Planner", "What if we change the fee?", "What-if fee slider; expected stop rate, extra stops, revenue at risk; in-range guard; logistic-model comparison", "T26"],
  ["09", "Model Quality & Lift", "How far can we trust each model?", "Decile lift actual vs expected; calibration; holdout metrics scorecard; DAX vs Python validation summary", "T19–T21, T28"],
  ["10", "Zip Detail (drill-through)", "What is the profile of this market?", "Census profile cards; actual vs expected orders; peer comparison", "T15"],
  ["11", "Glossary & Method", "How were these numbers built?", "Definitions, decision rules, data sources, as-of dates", "—"],
], [0.35, 1.3, 1.7, 3.2, 0.8], { size: 14 }));
add(H2("4.3 Walkthrough example — Fee & First-Year Stops"));
add(P("A board member sees a bubble chart where every circle is a monthly fee and its size is the number of subscribers who started at that fee in 2004–2005. Two lines are drawn: the grey unweighted line is almost flat (R² 0.001); the red weighted line rises clearly (R² 0.33). The headline card reads, in the baseline: 'Each additional $10 of monthly fee is associated with about 2.7 points higher first-year stop rate.' The scenario page then converts a proposed fee change into expected additional stops and revenue at risk, and warns if the proposed fee lies outside the observed range. The Model Quality page shows whether the subscriber-level model, which controls for market, channel and rate plan, agrees."));

// ---------- 5 Findings & conclusion ----------
add(H1("5. Findings & Conclusion — Verified Results"));
add(P("Rewritten after Phase 3 with the verdicts reached under the decision rules fixed in Section 1.4. Every figure is reproducible from the notebooks in _PythonNotebook\\ and, where the report shows it, equals the validated DAX measures."));
add(table(["ID", "Hypothesis (short)", "Verdict", "Key evidence", "Decision it informs"], [
  ["H1", "Weekly cycle in daily starts", "Supported", "Day of week explains 18% of deviance; Thursday 1.66× Wednesday; Wednesday lowest every year 2002–06", "Time campaigns and staffing Thursday–Monday"],
  ["H2", "Education linearly related to public assistance (MN)", "Rejected", "R² 0.005, ρ −0.02; flat deciles and LOWESS; 8 of 50 states reach R² 0.10", "Do not target on this proxy"],
  ["H3", "Penetration rises with income and education", "Supported", "β +0.26 and +0.33; R² 0.30; CV R² 0.30", "Affluence profile defines expected demand"],
  ["H4", "Income and education overlap", "Supported", "VIF 2.1; second predictor adds 0.03 R²", "Treat as one signal in audiences"],
  ["H5", "Lower price, more $20 books", "Partly supported", "−5.7 units per $1, HAC CI includes 0; elasticity −0.8; controlled CI includes 0", "No deep discounts on books; group-specific policy"],
  ["H6", "Price line ranks months despite low R²", "Supported", "Out-of-time Spearman 0.61; lift 10.9×; levels over-predicted", "Use for ranking, not forecasting"],
  ["H7", "Fee raises first-year stops; weighting matters", "Supported", "WLS +2.7 points per $10 (R² 0.33) vs OLS R² 0.001; robust to every sensitivity", "Price for retention"],
  ["H8", "Fee effect survives controls", "Supported", "Odds ratio 1.20 per $10; 2005 holdout AUC 0.61", "Target retention offers by fee, market, channel"],
  ["H9", "Under-penetration clusters geographically", "Supported", "Moran's I 0.41 (p 0.001); top decile holds 69% of 64k potential orders; California 32%", "Geo-targeted expansion list"],
], [0.4, 1.7, 0.9, 2.6, 1.6], { size: 14 }));
add(callout("Strategic summary", ["The solution's value is not the line itself but the discipline around it: weight correctly, test the shape, validate out of sample, and act only on relationships that pass.", "Seven of nine hypotheses are supported, one partly and one rejected. Weighting changed two conclusions (fee and penetration): the unweighted fee line shows no relationship, and unweighted penetration lines over-state orders by 11–12%. The decisions supported by evidence: time campaigns to the weekly rhythm; expand into the High-potential zip tier (California first); keep book discounts shallow and set price policy by product group; and price monthly fees with the cost in first-year stops made explicit."], RED));

// ---------- 6 Technical specs ----------
add(H1("6. Technical Specifications"));
add(H2("6.1 Semantic model changes (Phase 1, after approval)"));
add(table(["Change", "Detail"], [
  ["Backup", "Copy PBIReport.SemanticModel\\definition and PBIReport.Report\\definition to _backup\\phase1_before_<yyyymmdd>\\ (+ zip)."],
  ["Date table", "Mark Calendar as date table; restrict to 1958–2017 in Power Query; turn off auto date/time (removes 6 LocalDateTables + template)."],
  ["Relationships", "Orders[OrderDate] → Calendar[Date]; Subscribers[StartDate] → Calendar[Date] (active), Subscribers[StopDate] → Calendar[Date] (inactive, USERELATIONSHIP); Orders[CustomerId] → Customers; Orders[ZipCode] → ZipCensus[zcta5] (many-to-one, single direction)."],
  ["ZipCensus trim", "Keep ≈25 columns: keys, Stab, County, lat/long, TotPop, TotHHs, MedianHHInc, AvgHHInc, pctBachelorsormore, pctNumHHPubAssist, pctPoor, pctOwnerOcc, MedianAge, pctUnemployedCLF, MedianHValue and similar candidates for T14."],
  ["Calculated columns", "Subscribers[Is First-Year Stop], Subscribers[Is 2004-05 Cohort]; OrderLines[Order Month] via relationship. Sort keys in Power Query only."],
  ["Helper tables", "Fee Groups (distinct MonthlyFee, sort key); Census X / Census Y field parameters; What-if 'Fee Change' (−20 to +20, step 1); KPI Order; Pillars; Book Months (month grain for P4 regression)."],
  ["Hygiene", "All measures in _Measures with numbered folders, description and format string; DIVIDE for ratios; variables; future-date guards via [Last Order Date] / [Last Start Date]."],
], [1.2, 5], { size: 16 }));
add(H2("6.2 Measure catalogue (planned)"));
add(table(["Folder", "Measures", "Notes"], [
  ["00 Base", "Subscribers, Subscriber Starts, Active Subscribers, Stops, Orders, Order Lines, Units Sold, Revenue, Avg Unit Price, Households, Zips, Last Order Date, Last Start Date", "Simple aggregates; format strings set."],
  ["01 Narrative", "Headline Executive, Headline Demand, Headline Penetration, Headline Price, Headline Fee, Data As Of", "Text measures for headline cards."],
  ["02 Demand Rhythm", "Starts 7D MA, Starts 28D MA, DOW Index, Avg Starts per Day, Starts vs MA %", "Window via DATESINPERIOD with guards."],
  ["03 Relationship Engine", "Fit n, Fit Slope, Fit Intercept, Fit R², Fit r, Fitted Y, Residual Y", "LINESTX over selected X/Y field parameters; sufficient-statistics twin for validation."],
  ["04 Penetration", "Penetration, Penetration per 1,000 HH, Pen Slope (income / education / assistance), Pen R² (each), Expected Orders, Orders Residual, Potential Orders", "Zip grain; single-predictor fits in DAX, multiple from Python."],
  ["05 Price & Volume", "Monthly Avg Price, Monthly Units, Price Slope, Price Intercept, Price R², Expected Units, Units Residual, Elasticity (log-log)", "Book $20 slice parameterised by group and full price."],
  ["06 Fee & Retention", "Cohort Subscribers, First-Year Stops, First-Year Stop Rate, Wilson Low, Wilson High, OLS Slope / Intercept / R² (unweighted), WLS Slope / Intercept / R², Expected Stop Rate (WLS), Fee Residual", "Weighted sums SUMX over Fee Groups."],
  ["07 Model Quality", "Decile Actual, Decile Expected, Lift Top/Bottom, RMSE, MAE, Validation Pass Rate", "Lift uses Python decile assignment."],
  ["08 Scenario", "Fee Change, Scenario Fee, Scenario Stop Rate, Scenario Extra Stops, Revenue at Risk, In-Range Flag", "What-if parameter."],
  ["09 Helpers", "Colour rules, dynamic titles, sort helpers", "Hidden."],
], [1.3, 3.8, 1.9], { size: 15 }));
add(P("Expected scale: about 75 measures. Full expressions, format strings and descriptions are extracted from TMDL into the appendix in Phase 6.", { run: { size: 18, color: GREY } }));

add(H2("6.3 DAX validation (Phase 2)"));
add(table(["Item", "Specification"], [
  ["Folder", "_DaxValidation\\ : 00_dax_validation.ipynb, dax_engine.py, pipeline.py, queries.dax, reference\\ (CSV + manifest), results\\ (scorecard, discrepancy log, coverage)."],
  ["Grains", "Totals; by year; by month; by market, channel, rate plan; by fee group; by state and sample zips; by product group; by decile; scenario values."],
  ["Engine rules", "BLANK arithmetic and comparisons; blank row for missing keys; Fixed Decimal 4 dp half-away-from-zero; DISTINCTCOUNT; ALLSELECTED; DATESINPERIOD bounds; LINESTX equivalence."],
  ["Pass criterion", "Every measure, every cell, |diff| ≤ 1e-9 (relative where values are large); 100% coverage."],
], [1, 5], { size: 16 }));

add(H2("6.4 Python notebooks (Phase 3)"));
add(table(["Notebook", "Content", "Key outputs"], [
  ["01_data_preparation", "Ingest _Data\\raw; rebuild daily starts, zip penetration, monthly book, fee-group and subscriber tables with the SQL listing rules; reconcile to DAX", "Parquet layers, data dictionary"],
  ["02_method_crosschecks", "Sufficient statistics vs matrix algebra vs statsmodels vs DAX for every regression (T28)", "Cross-check table"],
  ["03_demand_rhythm", "T01–T04, H1", "daily_starts_model.csv"],
  ["04_relationship_discipline", "T05–T09, H2 (MN and all states)", "state_fits.csv"],
  ["05_market_penetration", "T10–T15, H3, H4, H9", "zip_analytics.csv"],
  ["06_price_volume", "T16–T18, H5", "monthly_price_model.csv"],
  ["07_fee_retention", "T22–T27, H7, H8", "fee_analytics.csv, logistic coefficients"],
  ["08_model_quality", "T19–T21, H6; holdout scorecards", "model_quality.csv"],
  ["09_powerbi_exports", "Consolidate exports with sort orders and manifests", "bf_results.csv (long), bf_test_results.csv, manifests"],
], [1.6, 3.4, 2], { size: 15 }));
add(P("Structure: _PythonNotebook\\ with _Data\\ (parquet), outputs\\, images\\ (NN_name.png), bflib\\ (config, io, prep, regress, diagnostics, viz, report), requirements.txt, README.md, run_notebooks.py. Every notebook: Introduction & Hypotheses → Review → Methodology → Analysis → Conclusion → Recommendations, with a data-caveats paragraph."));

add(H2("6.5 Integration and report build (Phases 4–5)"));
[
  "Power Query parameter for the outputs folder; sort-order columns built in Power Query; explicit culture; refresh only new tables.",
  "Zip Analytics 1:1 bidirectional with ZipCensus[zcta5]; Fee Analytics related to Fee Groups; long result tables disconnected and filtered per visual.",
  "Report generated by _staging\\build_report.py (PBIR page.json / visual.json), CorporateRed.json theme registered in report.json, validated against Microsoft PBIR schemas, installed with Desktop closed.",
  "The existing blank 'Page 1' is removed; no other report pages exist.",
].forEach(t => add(B(t)));

// ---------- 7 Roadmap ----------
add(H1("7. Roadmap, Standards and Risks"));
add(H2("7.1 Phased roadmap"));
add(table(["Phase", "Deliverables", "Done when"], [
  ["Steps 1–2 Review & plan", "This document; audit; data profile; baseline", "Plan approved; open questions answered"],
  ["1 Model foundations", "Backup; model cleanup; relationships; helper tables; _Measures (~75) with folders, descriptions, formats; DAX test queries", "Every measure returns expected values; TMDL on disk updated"],
  ["2 DAX validation", "_DaxValidation\\ notebook, engine, references, scorecard", "100% of measures pass at 1e-9"],
  ["3 Python notebooks", "Notebooks 01–09, bflib, parquet layers, images, outputs, README", "Clean top-to-bottom run; verdicts recorded"],
  ["4 Integration", "Python outputs in the model; relationships; reconciliation", "Aggregates reconcile to Python; TMDL saved"],
  ["5 Leadership report", "11 pages, theme, PBIR generator, schema validation, backup", "All pages load with zero visual errors; executive review passed"],
  ["6 Documentation", "_doc\\ master .docx and .pdf with TMDL-derived dictionaries", "TOC updates; every object documented"],
  ["7 Hand-over + decision-science report", "Maintenance table; decision-science walkthrough .docx/.pdf with large visual screenshots", "Hand-over accepted"],
], [1.4, 3.2, 2], { size: 15 }));
add(H2("7.2 Technical standards"));
[
  "Back up before every model or report change; ask before changing model logic.",
  "Close Power BI Desktop before offline TMDL/PBIR edits; save (Ctrl+S) after live edits and verify TMDL on disk.",
  "Sort-by columns created in Power Query, never as DAX calculated columns.",
  "Python: pinned requirements, fixed seed, shared library, UTF-8 CSV with ISO dates, SHA-256 manifests.",
  "Charts: colour-blind-safe palette, single axis, inspected for clipping and overlap, saved with notebook prefix.",
].forEach(t => add(B(t)));
add(H2("7.3 Risk register"));
add(table(["Risk", "Impact", "Mitigation"], [
  ["Weak fits (R² <0.1) presented as laws", "Wrong decisions", "R², CI and verdict shown beside every line; decision rules fixed in advance"],
  ["Small groups distort unweighted regression", "Misleading fee conclusion", "WLS by default; minimum-support sensitivity"],
  ["Extrapolation beyond observed X", "Unreliable scenarios", "In-range guard on scenario measures and visuals"],
  ["Collinear predictors read as separate levers", "Over-claimed drivers", "VIF, standardised β, ridge comparison"],
  ["Right-censoring of late-2005 starts (data ends 2006-12-28)", "Slight understatement of first-year stops", "Sensitivity excluding last 3 days of 2005 starts; caveat in report"],
  ["Price confounded by promotion and season", "Biased elasticity", "Month and campaign-discount controls; HAC errors"],
  ["5 m-row Subscribers table in DAX", "Slow visuals", "Pre-aggregated Fee Groups and daily tables; measure profiling"],
  ["Desktop overwrites offline edits", "Lost work", "Desktop closed for file edits; backups; on-disk verification"],
], [2, 1.4, 2.8], { size: 15 }));
add(H2("7.4 Delivery log"));
add(table(["Version", "Date", "Phase", "Summary", "Status"], DELIVERY_LOG, [0.6, 0.9, 0.8, 3.7, 1], { size: 15 }));

// ---------- 8 Open questions ----------
add(H1("8. Decisions and Sign-Off"));
add(P("**Resolved 14 November 2026:** the plan was approved with all recommended defaults. The decision column records how each was applied in Phase 1."));
const APPLIED = {
  Q1: "Applied: file left untouched, out of scope.",
  Q2: "Applied: 24 source columns kept (+1 calculated).",
  Q3: "Applied, except the 1958–2017 Calendar range: needs a source refresh, deferred (see 9.4).",
  Q4: "Applied: Subscribers[Is First-Year Stop].",
  Q5: "Applied.", Q6: "Applied: all currency formats now $.", Q7: "Applied: Small Fee Group Flag measure.",
  Q8: "Chapter universe built in DAX; all-zip sensitivity in Phase 3.", Q9: "For Phase 3.", Q10: "Created in Phases 2–3.",
  Q11: "Confirmed.", Q12: "Applied: Temp\\ removed (clean clone, no local changes).", Q13: "Applied: _Data\\build_manifest.py, 9 files.", Q14: "Applied: this is v0.2.",
};
const QROWS = [
  ["Q1", "_Data\\telecom_churn_model.csv (7,043 customers) is not in the model and is a different domain. In scope?", "Out of scope; leave the file untouched."],
  ["Q2", "Trim ZipCensus from 666 to about 25 columns?", "Yes (large model-size and clarity gain)."],
  ["Q3", "Turn off auto date/time, delete the 6 local date tables, mark Calendar as the date table and restrict it to 1958–2017?", "Yes."],
  ["Q4", "First-year stop definition: Tenure <365 and StopType recorded (CP7/8/10) or the CP9 variant (Tenure <364)?", "Tenure <365 and StopType recorded; CP9 variant shown only as a replication note."],
  ["Q5", "Keep Customers and Campaigns tables; leave ZipCounty.tsv out of the model?", "Yes."],
  ["Q6", "Currency label: model uses £, data is US retail. Which symbol?", "$ (matches the source and the reference)."],
  ["Q7", "Minimum fee-group size for charts and unweighted fits?", "Show all groups, weight by size; flag groups <100 subscribers."],
  ["Q8", "Penetration universe: chapter's zips with ≥1 order, or all zips with ≥1,000 households including zero-order?", "Both: chapter universe as primary replication, all-zip version as sensitivity and for the target list."],
  ["Q9", "Holdout windows?", "P4: last 12 months; P5 logistic: train 2004–05 starts, test 2006 starts (first-year outcome where observable)."],
  ["Q10", "Folder names: _DaxValidation\\ and _PythonNotebook\\ at project root (to be created)?", "Yes."],
  ["Q11", "Python runtime: C:\\Python\\Python312 (pandas, statsmodels, scikit-learn, pyarrow, Jupyter present)?", "Yes, with a pinned requirements.txt."],
  ["Q12", "Temp\\ contains a clone of an unrelated repository. Remove?", "Remove after approval."],
  ["Q13", "Regenerate _Data\\raw\\_manifest.csv for all 9 files offline (row counts, SHA-256)?", "Yes, without touching the database."],
  ["Q14", "Is this living document kept as .docx in _doc\\ and regenerated each phase from _doc\\build\\build_plan.js?", "Yes."],
];
add(table(["#", "Question", "Approved default", "Applied"], QROWS.map(r => [...r, APPLIED[r[0]]]), [0.4, 2.8, 2.2, 2], { size: 14 }));
add(H2("Sign-off checklist"));
const tick = (t, done) => add(new Paragraph({ children: [run(done ? "☑  " : "☐  ", { size: 20, color: done ? TEAL : RED }), ...rich(t)], spacing: { after: 80 } }));
[
  ["Pillars, hypotheses and decision rules approved", true],
  ["Techniques catalogue and priorities approved", true],
  ["Report page list approved", true],
  ["Model changes and removal list approved", true],
  ["Open questions Q1–Q14 answered", true],
  ["Approval to start Phase 1 (Model Foundations)", true],
  ["Phase 1 reviewed; approval to start Phase 2 (DAX validation)", true],
  ["Phase 2 reviewed; decision on D1; approval to start Phase 3 (Python notebooks)", true],
  ["Phase 3 reviewed; approval to start Phase 4 (integrate Python results into Power BI)", true],
  ["Phase 4 reviewed; approval to start Phase 5 (leadership report)", true],
  ["Phase 5 reviewed; approval to start Phase 6 (documentation)", true],
  ["Phase 6 reviewed; approval to start Phase 7 (hand-over) and the decision-science document", true],
  ["Phase 7 reviewed; hand-over accepted", true],
].forEach(([t, d]) => tick(t, d));

// ---------- 9 Phase records ----------
add(H1("9. Phase Records"));
add(H2("9.1 Phase 1 — Model Foundations (as built)"));
add(P("Phase 1 built the governed KPI layer that every report page and notebook will use. All changes were made live in Power BI Desktop through the modelling connection, after a full backup."));
add(table(["Area", "What was done"], [
  ["Backup", "_backup\\phase1_before_20261114\\ (SemanticModel and Report definitions, .pbip, .pbism, .pbir) + phase1_before_20261114.zip."],
  ["Housekeeping", "Temp\\ (unrelated clone) removed. _Data\\raw\\_manifest.csv rebuilt offline for all 9 extracts by _Data\\build_manifest.py (rows, columns, bytes, SHA-256)."],
  ["Date handling", "Six LocalDateTables and the date template deleted; auto date/time turned off; Calendar marked as the date table on [Date]."],
  ["ZipCensus", "642 unused columns deleted; Power Query now selects the 24 kept columns (Table.SelectColumns) so a future refresh matches the model."],
  ["Formats", "UnitPrice, TotalPrice (OrderLines, Orders), FullPrice and MonthlyFee changed from £ to $."],
  ["Relationships", "Added Orders→Calendar, Subscribers[StartDate]→Calendar (active), Subscribers[StopDate]→Calendar (inactive), Orders→Customers, Orders[ZipCode]→ZipCensus[zcta5], Subscribers[MonthlyFee]→Fee Groups. Auto-detected relationships renamed descriptively. 9 relationships in total."],
  ["Calculated columns", "Subscribers[Is 2004-05 Cohort], Subscribers[Is First-Year Stop], ZipCensus[Orders (All Time)]."],
  ["Helper tables", "_Measures; Fee Groups (51 fees); Census X and Census Y selectors (13 variables, sort columns); Fee Change what-if (−$20 to +$20); Decile (1–10)."],
  ["Measures", "98 measures in _Measures, each with a description and format string, in folders 00 Base (13), 01 Narrative (7), 02 Demand Rhythm (6), 03 Relationship Engine (9), 04 Penetration (14), 05 Price & Volume (11), 06 Fee & Retention (18), 07 Model Quality (7), 08 Scenario (9), 09 Helpers (4, hidden)."],
], [1.2, 5], { size: 15 }));
add(H2("9.2 Test results"));
add(P("Every measure was evaluated in one query under a combined filter (no errors), then tested at the grains below. Python figures come from the offline baseline (Section 2.4)."));
add(table(["Grain / test", "Power BI result", "Check"], [
  ["Row counts and totals", "Orders 192,983; lines 286,017; units 435,384; revenue $13,708,896.30; subscribers 5,068,035", "= offline extracts"],
  ["Day (2004-03-07)", "Starts 7D MA 1,868.571 = 13,080 ÷ 7; MA blank after last start date", "= hand calculation; guard works"],
  ["Day of week (2004)", "Thursday index 1.11, Wednesday 0.67", "Headline text correct"],
  ["Stops (all dates)", "2,677,076 = V 1,871,111 + I 790,457 + M 15,508", "= profile"],
  ["Zip, Minnesota", "n 879; slope −0.019535; intercept 0.033201; R² 0.00508; r −0.0713; t −2.12", "= Python and LINESTX"],
  ["Zip, penetration (all states)", "10,175 zips; R² education 0.273, income 0.251, public assistance 0.036", "= Python"],
  ["Month, BOOK $20", "76 months; slope −5.6789; R² 0.110; elasticity −0.83; expected units sum = actual (3,949)", "= Python to 7 significant digits (see 9.3)"],
  ["Decile (CP6)", "NTILE sizes 8,8,8,8,8,8,7,7,7,7; in-sample lift 11.5×", "Rule matches SQL NTILE"],
  ["Fee group", "33 groups; OLS R² 0.001; WLS slope 0.002737, R² 0.329; stop rate 27.2% (Wilson 27.16–27.27%)", "= Python exactly"],
  ["Market", "WLS R² Gotham 0.28, Metropolis 0.38, Smallville 0.46; OLS R² ≤0.03 in each", "Weighting lesson holds in every market"],
  ["Scenario (+$10)", "+65,839 first-year stops; stop rate 27.2% → 30.0%; indicative net fee revenue +$171 m a year", "Interpolation flag = 1"],
], [1.5, 3.4, 1.6], { size: 14 }));
add(H2("9.3 Design decisions made during Phase 1"));
[
  "**Fast regression engine.** LINESTX took about 1 s per fit over 33k zips; the zip-level fits (folders 03 and 04) now use centred sufficient statistics (the reference SQL method, in a numerically stable two-pass form), which take about 30 ms and agree with LINESTX to 14 significant digits. A state-level penetration table fell from 14 s to 0.8 s. LINESTX remains in the month and fee-group fits (76 and 33 rows) and becomes the independent cross-check in Phase 2.",
  "**All-time orders for the penetration model.** ZipCensus[Orders (All Time)] keeps the penetration regression identical to the chapter and to Python regardless of date slicers; [Penetration] itself still responds to dates.",
  "**Fixed-decimal prices.** UnitPrice is a 4-dp currency type, so DAX averages are rounded to 4 dp; this explains the 7th-digit difference in the price slope and is a rule the Phase 2 Python engine must replicate.",
  "**Scenario economics.** 'Revenue at risk' alone was misleading (it went negative for fee cuts and ignored extra fees from retained customers); a net fee-revenue measure was added and the headline now reports the net effect, labelled indicative.",
  "**Headline guard.** The day-of-week headline ignored the Calendar blank member; fixed. 'Starts vs 7D MA %' is now blank above day level.",
].forEach(t => add(B(t)));
add(H2("9.4 Findings and open items carried forward"));
add(table(["#", "Item", "Proposed handling"], [
  ["F1", "The unweighted penetration line over-predicts total orders (213,715 expected vs 181,766 actual) because small zips count as much as large ones — the same weighting lesson as the fee model.", "Phase 3 notebook 05 tests a household-weighted fit; the target list (Potential Orders) will come from the better model."],
  ["F2", "The 1958–2017 Calendar range was not applied: it needs a data refresh from the source database, which this project does not use.", "Keep 1950–2050 for now (no effect on results); apply on the next scheduled refresh if wanted."],
  ["F3", "The 'in range' guard uses fee groups with ≥100 subscribers ($10–$300 in the full cohort), which a ±$20 change never leaves.", "Phase 3 will test whether a tighter guard (dense fees $20–$60) is more useful."],
  ["F4", "Price MAPE is 469% because some months sell very few units.", "Use RMSE and MAE as primary error measures; MAPE kept for completeness."],
  ["F5", "On-disk TMDL verified after save (14 Nov 2026): 14 tables, no auto date tables, auto date/time off, Calendar marked as date table, 9 relationships (StopDate inactive), ZipCensus 25 columns with the matching Power Query step, 3 calculated columns, 98 measures in 10 folders, every measure with a description and a format string.", "Closed."],
  ["F6", "The check found four census income columns (MedianHHInc, AvgHHInc, PCI, MedianHValue) still formatted in £; corrected to $ live. They are fixed-decimal (currency) types, so the Phase 2 engine must treat them as 4-dp decimals.", "Closed: saved and verified on disk (no £ formats remain)."],
], [0.4, 3.4, 2.6], { size: 14 }));

add(H2("9.5 Phase 2 — DAX Validation (as built)"));
add(P("Phase 2 proves that every DAX measure calculates identically from the raw offline data. An independent Python implementation of all 98 measures was reconciled, cell by cell, with results queried from the model open in Power BI Desktop."));
add(table(["Step", "What was done"], [
  ["Backup", "_backup\\phase2_before_20261114\\ (+ zip). No DAX was changed in this phase."],
  ["Catalogue", "build_catalog.py parses the saved _Measures.tmdl into measures_catalog.json / .csv: 98 measures, 10 folders, every one with a description."],
  ["Reference values", "grains.py defines 26 test grains (total; year; year-month; day; end-of-data guards; day of week; market; channel × rate plan; fee group; fee group within a market; fee change; state; zip in Minnesota; 169 census X×Y pairs in Minnesota and nationally; penetration by X and by state; month for BOOK $20; product group; full price; decile; gender; campaign channel). run_reference.ps1 executed them through ADOMD.NET and wrote full-precision CSVs, column types and a SHA-256 manifest."],
  ["Pipeline", "pipeline.py rebuilds all tables from _Data\\raw with the model's Power Query steps, types and calculated columns; baselines equal Power BI (row counts, revenue $13,708,896.30, 435,384 units, cohort 2,405,526, 654,742 first-year stops)."],
  ["Engine", "dax_engine.py re-implements every measure with DAX semantics (filter propagation, blank members, ALLSELECTED, marked date table, BLANK arithmetic, Fixed Decimal rounding, LINESTX, FORMAT)."],
  ["Reconciliation", "00_dax_validation.ipynb verifies reference integrity, rebuilds the data, reconciles every cell and exports results\\ (summary, scorecard, coverage, discrepancy log, remediation log, cell results, manifest). Executed top to bottom with no errors or warnings."],
], [1.2, 5], { size: 15 }));
add(callout("Result", "56,716 of 56,716 cells pass across 26 grains; all 98 measures covered; zero variance beyond a relative tolerance of 1e-9 (text, dates and BLANK exact). For measures defined as a difference (residuals) the tolerance is relative to the larger operand, because cancellation leaves the operands' rounding error."));
add(H3("Remediation log"));
add(table(["ID", "Classification", "Finding", "Action"], [
  ["R1", "Python engine", "Blank-member groups (BLANK year, state, gender) did not align", "Blank members built per dimension; NaN treated as BLANK"],
  ["R2", "Python engine", "Customers[Gender] holds empty strings (16,204 orders) that Power BI keeps apart from BLANK", "Pipeline keeps empty text as \"\""],
  ["R3", "Python pipeline", "Extract writes 0.5 as '.5000'", "Fixed Decimal parser fixed"],
  ["R4", "Python engine", "Expected Units differed by 0.00066 at grand total", "Probe queries showed DAX types double × currency as currency (4 dp); replicated"],
  ["R5", "Python engine", "Constant-price slices (FREEBIE at $0, BOOK at $148)", "Replicated LINESTX: slope 0, intercept mean, R² 0, SE 0"],
  ["R6", "Tolerance", "Units Residual is a difference of two values near 435,384", "Difference measures judged relative to the larger operand"],
  ["R7", "Python engine", "Constant measures recomputed on every call", "Cached; full run ≈ 3 minutes"],
], [0.4, 1.2, 2.8, 2.6], { size: 14 }));
add(H3("Decision needed and notes"));
add(table(["#", "Item", "Proposal"], [
  ["D1", "When a product slice never changes price (FREEBIE items at $0; BOOK at $148), Price Slope, Price R² and Elasticity return 0, which a reader could take as 'price has no effect'. This is Power BI's LINESTX behaviour, not a calculation error.", "Return BLANK when the months' price variance is 0 (Price Slope, Intercept, R², SE, Elasticity, Expected Units, errors, deciles). Requires approval; validation would be re-run after the change."],
  ["D2", "All 169 census X×Y pairs nationally take 260 s in one query; a report visual shows one pair (≈1.5 s).", "No change; revisit only if a grid visual is designed."],
], [0.4, 3.6, 2.6], { size: 14 }));
add(P("**Decision (14 Nov 2026):** D1 approved and applied (see the delivery log); D2 noted."));

add(H2("9.6 Phase 3 — Python Analytics Notebooks (as built)"));
add(P("Phase 3 implemented the techniques catalogue as nine reproducible notebooks in _PythonNotebook\\ on the offline extracts. Each notebook follows Introduction & Hypotheses → Review → Methodology → Analysis → Conclusion → Recommendations, with the decision rules fixed in Section 1.4 and data caveats."));
add(table(["Notebook", "Techniques", "Result"], [
  ["01 Data preparation", "Eight parquet layers built with the SQL listing rules", "10 of 10 totals and 11 of 11 grain checks equal Power BI (≤ 5e-16)"],
  ["02 Method cross-checks", "SQL formula, numpy, statsmodels, DAX for every regression; Wilson; NTILE", "All routes agree (≤ 4e-13); CP12 matrix algebra exact"],
  ["03 Demand rhythm", "T01–T04", "H1 Supported"],
  ["04 Relationship discipline", "T05–T09, state and census-pair replication", "H2 Rejected"],
  ["05 Market penetration", "T10–T15, model selection, Moran's I, target list", "H3, H4, H9 Supported"],
  ["06 Price and volume", "T16–T18, elasticity by group", "H5 Partly supported"],
  ["07 Fee and retention", "T22–T27, logistic out of time, scenario", "H7, H8 Supported"],
  ["08 Model quality", "T19–T21, scorecard", "H6 Supported"],
  ["09 Power BI exports", "zip_analytics, fee_analytics, bf_results, bf_test_results, model_coefficients, data_dictionary", "Keys, sort orders and totals verified; SHA-256 manifest"],
], [1.6, 2.6, 2.2], { size: 14 }));
add(P("Standards met: fixed seed; shared library (bflib); effect sizes and an assumption gate for every model; out-of-sample checks; validated colour-blind-safe palette with an automatic layout check on every figure (22 figures inspected by eye); a clean run from raw data executes all notebooks in about four minutes with zero errors and zero warnings."));
add(H3("Decisions and deviations"));
add(table(["#", "Item", "Handling"], [
  ["F1", "Unweighted penetration lines over-state total orders by 11–12%", "Closed: household-weighted model chosen for the chapter universe (CV R² 0.47; orders reconcile)"],
  ["P1", "With zero-order zips, every linear model predicts negative penetration for a third of zips; flooring over-states orders by 8%", "Target list scored with a Poisson model with a household offset (never negative; reconciles orders; CV R² 0.39)"],
  ["P2", "Q9 holdout for H8: 2006 starts have no complete first year before 28 Dec 2006", "Trained on 2004 starts, tested on 2005 starts"],
  ["F3", "Scenario guard ($10–$300) never triggers", "Closed: 94.9% of subscribers pay $20–$60; the dense band is exported as a flag for the report"],
  ["P3", "Empirical-Bayes prior over-shrank (library defect found in review)", "Fixed: n-weighted moment estimator; prior strength 28.7"],
], [0.4, 3.2, 2.8], { size: 14 }));

add(H2("9.7 Phase 4 — Python Results in Power BI (as built)"));
add(P("Phase 4 brought the notebook results into the semantic model so that report pages can slice them with the validated measures. Only information the model did not already hold was imported; nothing is stored twice."));
add(table(["Area", "What was done"], [
  ["Backup", "_backup\\phase4_before_20261115\\ (+ zip)."],
  ["Source", "Power Query parameter PythonOutputsFolder = _PythonNotebook\\outputs\\. Each table: Csv.Document (UTF-8) → promote headers → keep needed columns → blank text to null → explicit types (culture en-US) → friendly names. Only the five new tables were refreshed (local CSV files; the source database was not touched)."],
  ["Zip Analytics (32,989 rows)", "Expected penetration, expected / residual / potential orders, potential rank, target tier (+ Tier Sort), actual vs expected, Scored flag. Zip codes keep leading zeros (2,427 zips)."],
  ["Fee Analytics (51 rows)", "Empirical-Bayes stop rate, CP9 replication rate, fee band (+ Fee Band Sort built in Power Query), dense-band flag."],
  ["BF Results (7,776 rows)", "Every plotted notebook result in long form (25 result sets); Result Set, Item and Series sorted by their exported sort columns."],
  ["BF Test Results (9) and Model Coefficients (30)", "Hypothesis register with verdicts (sorted Supported → Partly → Rejected) and model coefficients, odds and rate ratios."],
  ["Relationships", "Zip Analytics[zcta5] 1:1 ZipCensus[zcta5] and Fee Analytics[Monthly Fee] 1:1 Fee Groups[Monthly Fee], both directions; BF Results, BF Test Results and Model Coefficients disconnected (filter by Result Set / Model)."],
  ["Measures", "16 new (114 in total): folder 10 Python Results (Zip Expected Orders, Zip Actual Orders, Zip Potential Orders, Zip Actual vs Expected, High-Potential Zips, High-Potential Share of Gap, Share of National Gap, EB Stop Rate, Result Value, Result X, Coefficient, Hypotheses Supported, Hypotheses Tested); Headline Hypotheses and Headline Market Potential (01 Narrative); Colour Verdict (09 Helpers)."],
], [1.5, 5], { size: 14 }));
add(H3("Reconciliation: Power BI against the Python outputs"));
add(table(["Check", "Power BI", "Python (notebooks 05, 07, 09)"], [
  ["Expected vs actual orders, scored zips", "181,766.0 vs 181,766", "181,766 (reconciles by construction)"],
  ["Potential orders (national)", "64,067", "64,067"],
  ["High-potential tier", "1,680 zips; 69% of the gap; actual orders 37,638 vs 82,068 expected", "Same"],
  ["California (state filters the zip scores)", "20,285 potential orders; 31.7% of the national gap; 47% of expected", "20,285; 32%; 47%"],
  ["Fee band filters subscribers", "Up to $25: 16.4% first-year stops … Over $60: 40.4%", "Same cohort counts and rates"],
  ["Hypothesis register", "7 of 9 supported, 1 partly, 1 rejected", "Same"],
], [2, 2.4, 2], { size: 14 }));
add(P("The Phase 2 validation was extended to the new tables, relationships and measures: the Python engine loads the five CSV files exactly as Power Query does, and eight new grains (tier, state, fee band, fee, notebook results, verdicts, coefficients, and California × High tier) bring the suite to 34 grains, all reconciling with zero failures. Two DAX behaviours were added to the engine: in a 1:1 relationship each table belongs to the other's expanded table, so ALLSELECTED or REMOVEFILTERS on ZipCensus or Fee Groups also clear Zip Analytics or Fee Analytics (the national fitted lines stay fixed on tier and fee-band rows, while a slicer still changes them); and the ZipCensus blank member carries across to Zip Analytics."));

add(H2("9.8 Phase 5 — Leadership Report (as built)"));
add(P("The report is generated, not hand-built: _staging\\build_report.py writes every page, visual and the theme deterministically, and refuses to write if any field it binds is missing from the saved TMDL. The blank starter page was removed."));
add(table(["Area", "What was done"], [
  ["Backup", "_backup\\phase5_before_20261115\\ (+ zip)."],
  ["Page standard", "1280 × 720, fit to page. Red header band with title and business question; page navigator; headline card (live narrative measure) with slicers; KPI card row; four or five core visuals; footer with method and the Data As Of measure."],
  ["Pages", "01 Executive Summary · 02 Demand Rhythm · 03 Is the Line Real? · 04 Penetration Drivers · 05 Market Potential · 06 Price & Volume · 07 Fee & First-Year Stops · 08 Fee Scenario Planner · 09 Model Quality & Lift · 10 Zip Detail (hidden drill-through on zip, with Back button) · 11 Glossary & Method."],
  ["Theme", "CorporateRed (registered resource): red #E60000 header and primary series, dark greys, teal #007C92 for positive; categorical palette checked for colour-blind separation (all checks pass); grey reserved for reference lines (unweighted fits, expected values)."],
  ["Live vs notebook visuals", "Live DAX: KPIs, headlines, scatters with fitted lines, weekday index, fee bubbles and WLS/OLS lines, decile lift, target list, state potential. Notebook results (BF Results, Model Coefficients, BF Test Results) are filtered per visual by Result Set and Series, and labelled with the notebook that produced them."],
  ["Scope choices", "Daily-starts chart fixed to 2004 (visual filter) so the moving averages stay readable; Model Quality page filtered to BOOK at $20 so live figures reconcile with notebook 08 (R² 0.110); price KPIs on page 06 are labelled \"(selection)\" because they follow the product slicer."],
  ["Validation", "powerbi-report-author validate: 0 errors, 0 warnings. All 11 pages rendered in Power BI Desktop and reviewed by screenshot; review fixes: navigator labels, default subtitles, totals rows, shape outlines, numeric axes for the scenario curves, series colours fixed to the series (not their rank), a duplicate visual key that hid one header band."],
], [1.5, 5], { size: 14 }));
add(H3("Open items for review"));
add(table(["#", "Item", "Proposed handling"], [
  ["R1", "Long headlines are cut to one line in the headline card (the card does not wrap in this Desktop build)", "Shorten the narrative measures (model change, needs approval) or accept; full text is in the card tooltip"],
  ["R2", "Notebook series names appear as exported codes in a few legends (for example expected_units)", "Accept, or add a display-label column in notebook 09 and Power Query (needs approval)"],
  ["R3", "Calendar[DOW] has no sort column, so weekday bars are sorted by index (busiest first)", "Accept (reads as a ranking), or add a sort-by-column (model change)"],
], [0.4, 3.2, 2.8], { size: 14 }));

add(H2("9.9 Phase 6 — Master Documentation (as built)"));
add(P("The documentation is generated from the project itself, so it can be rebuilt after every change: collect_master.py reads the saved TMDL, the plan tables, the notebook outputs, the manifests, the validation summary and the report screenshots; build_master.js renders the Word file; finalize_word.ps1 updates the contents, the lists of figures and tables and every caption number in Word; the PDF is then exported in Word (File > Export, bookmarks from headings)."));
add(table(["Area", "What was done"], [
  ["Deliverables", "_doc\\BestFitLine_Solution_Documentation.docx and .pdf (61 pages)."],
  ["Structure", "Executive summary; 1 Executive overview; 2 Literature & methodology review; 3 Architecture & data model; 4 Report walkthrough (11 pages, each with question, screenshot, how to read, insight, board interpretation); 5 Python analytics & hypotheses (H1–H9 with rules, evidence, caveats and 22 notebook figures); 6 Recommendations & playbook; 7 Operations & maintenance; Appendices A–G."],
  ["Dictionaries", "Appendix A: all 114 measures with folder, description, format and DAX; Appendix B: all 150 columns with type, format, sort column and calculated-column DAX; Appendix C: Power Query M for every partition; Appendix E: Python export dictionary; Appendix F: file manifests with SHA-256."],
  ["Accuracy note", "The semantic model's source tables are imported from SQL Server (SQLBook) and were not refreshed during the project (offline rule); Python and the DAX validation use only the offline extracts, reconciled to the model. The documentation states this explicitly."],
  ["Rebuild", "python collect_master.py → node build_master.js → powershell -File finalize_word.ps1 (in _doc\\build)."],
], [1.5, 5], { size: 14 }));

add(H2("9.10 Phase 7 — Hand-over and Decision-Science Report (as built)"));
add(table(["Area", "What was done"], [
  ["Hand-over runbook", "README.md at the project root: deliverables, folder map, environment, maintenance table (refresh source data, refresh Python results, re-validate measures, change the model, change the report, update the documents) and lessons learned. The brief's template table was adapted to this solution's tables and scripts."],
  ["Decision-science report", "_doc\\BestFitLine_Decision_Science_Report (.docx and .pdf): summary for senior management with indicative impact; 1 Solution overview; 2 Review (practical lessons); 3 Methodology with the semantic model (model view from the TMDL) and a half-page profile with data preview for each dataset; 4 Analysis & insights: every report page with its decision, decision rule and each visual shown individually with what it shows and the decision reading; 5 Findings & conclusion with decisions, owners and limits."],
  ["Visual screenshots", "47 individual visuals cropped from 2× Power BI Desktop renders using each visual's position in the PBIR, so every chart is shown at full resolution."],
  ["Indicative impact", "Market gap 64,067 orders (≈ $4.6 m at the $71 average order value); +$10 on monthly fees ≈ 44,000–66,000 extra first-year stops per 2004–05 cohort with net first-year fee revenue +$171 m; impact figures are labelled indicative and associational."],
  ["Version control", ".gitignore re-includes _doc\\build (the generic build/ rule had hidden the document generators); node_modules and generated content files stay ignored."],
  ["Generator", "python collect_decision.py → node build_master.js decision_content.json BestFitLine_Decision_Science_Report → powershell -File finalize_word.ps1 BestFitLine_Decision_Science_Report; PDF exported in Word."],
], [1.5, 5], { size: 14 }));

// =====================================================================
const doc = new Document({
  creator: "Analytics", title: "The Best-Fit Line — Solution Plan", description: "Living review and implementation plan",
  styles: {
    default: { document: { run: { font: FONT, size: 20, color: DARK } } },
    paragraphStyles: [
      { id: "Heading1", name: "Heading 1", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 34, bold: true, color: RED }, paragraph: { spacing: { before: 0, after: 200 }, keepNext: true, outlineLevel: 0,
          border: { bottom: { style: BorderStyle.SINGLE, size: 8, color: RED, space: 6 } } } },
      { id: "Heading2", name: "Heading 2", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 26, bold: true, color: DARK }, paragraph: { spacing: { before: 280, after: 120 }, keepNext: true, outlineLevel: 1 } },
      { id: "Heading3", name: "Heading 3", basedOn: "Normal", next: "Normal", quickFormat: true,
        run: { font: FONT, size: 22, bold: true, color: TEAL }, paragraph: { spacing: { before: 200, after: 80 }, keepNext: true, outlineLevel: 2 } },
    ],
  },
  numbering: { config: [
    { reference: "bullets", levels: [{ level: 0, format: LevelFormat.BULLET, text: "\u25A0", alignment: AlignmentType.LEFT,
      style: { run: { color: RED, size: 14 }, paragraph: { indent: { left: 400, hanging: 260 } } } },
      { level: 1, format: LevelFormat.BULLET, text: "\u2013", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 800, hanging: 260 } } } }] },
    { reference: "numbers", levels: [{ level: 0, format: LevelFormat.DECIMAL, text: "%1.", alignment: AlignmentType.LEFT, style: { paragraph: { indent: { left: 400, hanging: 300 } } } }] },
  ] },
  sections: [
    { properties: { page: { size: { width: PAGE_W, height: 16838 }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN } } },
      children: cover },
    { properties: { page: { size: { width: PAGE_W, height: 16838 }, margin: { top: MARGIN, bottom: MARGIN, left: MARGIN, right: MARGIN }, pageNumbers: { start: 1 } } },
      headers: { default: new Header({ children: [new Paragraph({
        border: { bottom: { style: BorderStyle.SINGLE, size: 18, color: RED, space: 4 } },
        children: [run("The Best-Fit Line  |  Solution Review & Implementation Plan", { size: 16, color: GREY }), run(`   v${VERSION}`, { size: 16, color: RED, bold: true })] })] }) },
      footers: { default: new Footer({ children: [new Paragraph({ alignment: AlignmentType.RIGHT,
        children: [run(`${STATUS}  |  Page `, { size: 16, color: MID }), new TextRun({ children: [PageNumber.CURRENT], font: FONT, size: 16, color: MID })] })] }) },
      children: body },
  ],
});
const out = path.join(__dirname, "..", "BestFitLine_Solution_Plan.docx");
Packer.toBuffer(doc).then(b => { fs.writeFileSync(out, b); console.log("Wrote", out, b.length, "bytes"); });
