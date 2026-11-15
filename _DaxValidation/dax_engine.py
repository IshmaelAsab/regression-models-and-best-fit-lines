"""Python re-implementation of every DAX measure in the PBIReport semantic model (Phase 1, 98 measures).

The engine reproduces the DAX behaviours the measures rely on:
  * filter context with single-direction relationship propagation (dimension -> fact, Orders -> OrderLines);
  * the blank member of a dimension when fact keys have no match (Calendar, ZipCensus, Customers);
  * SUMMARIZECOLUMNS row/outer filters, auto-exist on same-table columns, and dropping all-blank rows;
  * ALLSELECTED (restores the outer/"shadow" filters), REMOVEFILTERS, KEEPFILTERS, TREATAS, USERELATIONSHIP;
  * the marked date table (a filter on Calendar[Date] via DATESINPERIOD replaces all Calendar filters);
  * BLANK arithmetic and comparisons (BLANK = 0 in + - and comparisons, BLANK * x = BLANK, DIVIDE -> BLANK);
  * Fixed Decimal (currency) columns: exact 4-dp sums, AVERAGE rounded half away from zero to 4 dp;
  * LINESTX outputs (slope, intercept, R², slope standard error) and FORMAT() patterns used by the headlines.
BLANK is represented by None throughout.
"""
from __future__ import annotations

import datetime as dt
import math
from decimal import ROUND_HALF_UP, Decimal
from functools import lru_cache

import numpy as np
import pandas as pd

from pipeline import CENSUS_CODES, CENSUS_NAMES, SCALE, Model

# --------------------------------------------------------------------------- BLANK helpers
B = None


def isb(v):
    return v is None


def add(a, b):
    if a is None and b is None:
        return None
    return (0 if a is None else a) + (0 if b is None else b)


def sub(a, b):
    if a is None and b is None:
        return None
    return (0 if a is None else a) - (0 if b is None else b)


def mul(a, b):
    if a is None or b is None:
        return None
    return a * b


def divide(a, b):
    """DAX DIVIDE(a, b): BLANK when b is BLANK/0 or a is BLANK."""
    if b is None or b == 0 or a is None:
        return None
    return a / b


def num(v):
    """BLANK as 0 for comparisons."""
    return 0 if v is None else v


def blank_if_zero_rows(n, value):
    return None if n == 0 else value


def f(v):
    """Decimal -> float for arithmetic with doubles."""
    return float(v) if isinstance(v, Decimal) else v


def cur_mul(b: float, x: np.ndarray) -> np.ndarray:
    """double * currency -> currency: the double product rounded (exact binary value) half away from zero to 4 dp."""
    q = Decimal(1).scaleb(-4)
    return np.array([float(Decimal(float(v)).quantize(q, rounding=ROUND_HALF_UP)) for v in b * x], dtype=float)


def fixed_avg(total_scaled: int, count: int) -> Decimal | None:
    """AVERAGE over a Fixed Decimal column: exact sum / count, rounded half away from zero to 4 dp."""
    if count == 0:
        return None
    q = Decimal(total_scaled) / Decimal(count)
    return (q.quantize(Decimal(1), rounding=ROUND_HALF_UP) / SCALE)


# --------------------------------------------------------------------------- FORMAT()
def _round_half_away(x: float, dp: int) -> Decimal:
    return Decimal(repr(float(x))).quantize(Decimal(1).scaleb(-dp), rounding=ROUND_HALF_UP)


def _group(s: str) -> str:
    neg = s.startswith("-")
    s = s.lstrip("-")
    whole, _, frac = s.partition(".")
    whole = f"{int(whole):,}"
    return ("-" if neg else "") + whole + ("." + frac if frac else "")


def fmt(v, pattern: str) -> str:
    if v is None:
        return ""
    if pattern == "d mmm yyyy":
        return f"{v.day} {v.strftime('%b')} {v.year}"
    if ";" in pattern:
        pos, neg = pattern.split(";")
        x = f(v)
        if x < 0:
            return fmt(-x, neg.replace("-", "", 1)).join(["-", ""]) if neg.startswith("-") else fmt(-x, neg)
        p = pos
        prefix = ""
        while p and p[0] in "+$":
            prefix += p[0]
            p = p[1:]
        return prefix + fmt(x, p)
    if pattern.startswith("$"):
        return "$" + fmt(v, pattern[1:])
    x = f(v)
    if pattern.endswith("%"):
        return fmt(x * 100, pattern[:-1]) + "%"
    grouping = pattern.startswith("#,")
    core = pattern[2:] if grouping else pattern
    dp = len(core.split(".")[1]) if "." in core else 0
    r = _round_half_away(x, dp)
    s = f"{r:.{dp}f}"
    if s.startswith("-") and float(r) == 0:
        s = s  # DAX keeps the sign of a tiny negative rounded to zero, e.g. "-0.00"
    return _group(s) if grouping else s


# --------------------------------------------------------------------------- filter context
IN = "in"
NOTBLANK = "notblank"


def F(*values) -> tuple:
    return (IN, frozenset(values))


class Ctx:
    """filters: effective filters; shadow: outer (SUMMARIZECOLUMNS filter-argument) filters for ALLSELECTED."""

    __slots__ = ("filters", "shadow", "stoprel", "_key")

    def __init__(self, filters=None, shadow=None, stoprel=False):
        self.filters = dict(filters or {})
        self.shadow = dict(shadow or {})
        self.stoprel = stoprel
        self._key = None

    def key(self):
        if self._key is None:
            self._key = (frozenset(self.filters.items()), frozenset(self.shadow.items()), self.stoprel)
        return self._key

    def copy(self):
        return Ctx(self.filters, self.shadow, self.stoprel)

    def set(self, col, filt):
        c = self.copy()
        c.filters[col] = filt
        return c

    def keep(self, col, filt):
        c = self.copy()
        old = c.filters.get(col)
        if old is None:
            c.filters[col] = filt
        elif old[0] == IN and filt[0] == IN:
            c.filters[col] = (IN, old[1] & filt[1])
        elif old[0] == IN and filt[0] == NOTBLANK:
            c.filters[col] = (IN, frozenset(v for v in old[1] if v is not None))
        else:
            c.filters[col] = filt
        return c

    def remove(self, table=None):
        """REMOVEFILTERS(table) / REMOVEFILTERS(): a 1:1 partner is part of the expanded table, so it is cleared too."""
        c = self.copy()
        tabs = expanded(table)
        c.filters = {k: v for k, v in c.filters.items() if table is not None and k[0] not in tabs}
        return c

    def allselected_table(self, table):
        tabs = expanded(table)
        c = self.copy()
        c.filters = {k: v for k, v in c.filters.items() if k[0] not in tabs}
        c.filters.update({k: v for k, v in c.shadow.items() if k[0] in tabs})
        return c

    def allselected_col(self, col):
        c = self.copy()
        c.filters.pop(col, None)
        if col in c.shadow:
            c.filters[col] = c.shadow[col]
        return c

    def use_stop(self):
        c = self.copy()
        c.stoprel = True
        return c


def col(t, c):
    return (t, c)


def expanded(table):
    """Tables whose filters a table-level modifier on `table` touches: the table and its 1:1 partner."""
    return {table, PAIRS[table][0]} if table in PAIRS else {table}


CAL, SUBS, ORD, OL, PROD, CUST, CAMP, ZIP, FEE, CX, CY, FCH, DEC = (
    "Calendar", "Subscribers", "Orders", "OrderLines", "Products", "Customers", "Campaigns", "ZipCensus", "Fee Groups",
    "Census X", "Census Y", "Fee Change", "Decile")
ZA, FA, BFR, BFT, MC = "Zip Analytics", "Fee Analytics", "BF Results", "BF Test Results", "Model Coefficients"
# 1:1 bidirectional relationships added in Phase 4: (table, key) <-> (partner, key)
PAIRS = {ZIP: (ZA, "zcta5", "zcta5"), ZA: (ZIP, "zcta5", "zcta5"), FEE: (FA, "Monthly Fee", "Monthly Fee"),
         FA: (FEE, "Monthly Fee", "Monthly Fee")}


# --------------------------------------------------------------------------- engine
class Engine:
    def __init__(self, m: Model):
        self.m = m
        self.tables = {CAL: m.calendar, SUBS: m.subscribers, ORD: m.orders, OL: m.orderlines, PROD: m.products,
                       CUST: m.customers, CAMP: m.campaigns, ZIP: m.zipcensus, FEE: m.fee_groups, CX: m.census_x,
                       CY: m.census_y, FCH: m.fee_change, DEC: m.decile, ZA: m.zip_analytics, FA: m.fee_analytics,
                       BFR: m.bf_results, BFT: m.bf_tests, MC: m.model_coefficients}
        cal_idx = pd.Series(np.arange(len(m.calendar)), index=m.calendar["Date"])

        def lookup(series: pd.Series, keys: pd.Series, n: int) -> np.ndarray:
            out = keys.map(series)
            return out.fillna(n).to_numpy(dtype=np.int64)

        nc = len(m.calendar)
        self.sub_start = lookup(cal_idx, m.subscribers["StartDate"], nc)
        self.sub_stop = lookup(cal_idx, m.subscribers["StopDate"], nc)
        self.sub_fee = lookup(pd.Series(np.arange(len(m.fee_groups)), index=m.fee_groups["Monthly Fee"]),
                              m.subscribers["MonthlyFee"], len(m.fee_groups))
        self.ord_cal = lookup(cal_idx, m.orders["OrderDate"], nc)
        self.ord_cust = lookup(pd.Series(np.arange(len(m.customers)), index=m.customers["CustomerId"]), m.orders["CustomerId"], len(m.customers))
        self.ord_camp = lookup(pd.Series(np.arange(len(m.campaigns)), index=m.campaigns["CampaignId"]), m.orders["CampaignId"], len(m.campaigns))
        self.ord_zip = lookup(pd.Series(np.arange(len(m.zipcensus)), index=m.zipcensus["zcta5"]), m.orders["ZipCode"], len(m.zipcensus))
        self.ol_ord = lookup(pd.Series(np.arange(len(m.orders)), index=m.orders["OrderId"]), m.orderlines["OrderId"], len(m.orders))
        self.ol_prod = lookup(pd.Series(np.arange(len(m.products)), index=m.products["ProductId"]), m.orderlines["ProductId"], len(m.products))
        # blank member exists when any fact key has no match in the dimension
        self.has_blank = {
            CAL: bool((self.sub_start == nc).any() or (self.ord_cal == nc).any()),
            ZIP: bool((self.ord_zip == len(m.zipcensus)).any()),
            CUST: bool((self.ord_cust == len(m.customers)).any()),
            CAMP: bool((self.ord_camp == len(m.campaigns)).any()),
            PROD: bool((self.ol_prod == len(m.products)).any()),
            FEE: bool((self.sub_fee == len(m.fee_groups)).any()),
        }
        # a 1:1 partner shares the dimension's blank member (e.g. a BLANK Zip Analytics[Tier] row)
        self.has_blank[ZA] = self.has_blank[ZIP]
        self.has_blank[FA] = self.has_blank[FEE]
        # numeric arrays used repeatedly
        s = m.subscribers
        self.s_cohort = s["Is 2004-05 Cohort"].to_numpy()
        self.s_fy = s["Is First-Year Stop"].to_numpy()
        self.s_fee = s["MonthlyFee"].to_numpy(dtype=float)
        self.s_startdate = s["StartDate"]
        self.ol_units = m.orderlines["NumUnits"].to_numpy(dtype=np.int64)
        self.ol_price = m.orderlines["UnitPrice"].to_numpy(dtype=np.int64)
        self.o_total = m.orders["TotalPrice"].to_numpy(dtype=np.int64)
        cal = m.calendar
        self.ol_year = np.append(cal["Year"].to_numpy(dtype=np.int64), -1)[self.ord_cal][self.ol_ord]
        self.ol_month = np.append(cal["Month"].to_numpy(dtype=np.int64), -1)[self.ord_cal][self.ol_ord]
        zc = m.zipcensus
        self.z_vals = {}
        for c in CENSUS_CODES:
            v = zc[c]
            arr = v.astype("float64").to_numpy(dtype=float, na_value=np.nan)
            self.z_vals[c] = arr / SCALE if c in ("MedianHHInc", "PCI", "MedianHValue") else arr
        self.z_hh = zc["TotHHs"].astype("float64").to_numpy(dtype=float, na_value=np.nan)
        self.z_o = zc["Orders (All Time)"].astype("float64").to_numpy(dtype=float, na_value=np.nan)
        # REMOVEFILTERS() measures are constants
        self.first_start = s["StartDate"].min().to_pydatetime()
        self.last_start = s["StartDate"].max().to_pydatetime()
        self.last_order = m.orders["OrderDate"].max().to_pydatetime()
        self.cal_dates = set(m.calendar["Date"])
        self.cache = {}
        self.mask_cache = {}

    # ---------------- table masks
    def own_mask(self, table, ctx: Ctx):
        """Own column filters plus filters arriving through a 1:1 bidirectional partner (Phase 4 tables)."""
        mask, blank_ok = self._base_mask(table, ctx)
        if table in PAIRS:
            partner, key, pkey = PAIRS[table]
            if self.has_filter(partner, ctx):
                pmask, pblank = self._base_mask(partner, ctx)
                keys = self.tables[partner][pkey][pmask]
                mask = mask & self.tables[table][key].isin(keys).to_numpy()
                blank_ok = blank_ok and pblank
        return mask, blank_ok

    def _base_mask(self, table, ctx: Ctx):
        """(row mask, blank-member visible) for a table under its own column filters."""
        key = (table, frozenset((k, v) for k, v in ctx.filters.items() if k[0] == table))
        hit = self.mask_cache.get(key)
        if hit is not None:
            return hit
        df = self.tables[table]
        mask = np.ones(len(df), dtype=bool)
        blank_ok = self.has_blank.get(table, False)
        for (t, c), filt in ctx.filters.items():
            if t != table:
                continue
            s = df[c]
            if filt[0] == NOTBLANK:
                mask &= s.notna().to_numpy()
                blank_ok = False
            else:
                vals = filt[1]
                nonnull = [v for v in vals if v is not None]
                mm = s.isin(nonnull).to_numpy() if nonnull else np.zeros(len(df), dtype=bool)
                if None in vals:
                    mm |= s.isna().to_numpy()
                else:
                    blank_ok = False
                mask &= mm
        res = (mask, blank_ok)
        if len(self.mask_cache) > 20000:
            self.mask_cache.clear()
        self.mask_cache[key] = res
        return res

    def ext(self, table, ctx):
        mask, blank_ok = self.own_mask(table, ctx)
        return np.append(mask, blank_ok)

    def has_filter(self, table, ctx):
        return any(k[0] == table for k in ctx.filters)

    def subs_mask(self, ctx: Ctx):
        key = ("SUBS", ctx.key())
        if key in self.mask_cache:
            return self.mask_cache[key]
        mask = self.own_mask(SUBS, ctx)[0].copy()
        if self.has_filter(CAL, ctx):
            mask &= self.ext(CAL, ctx)[self.sub_stop if ctx.stoprel else self.sub_start]
        if self.has_filter(FEE, ctx) or self.has_filter(FA, ctx):
            mask &= self.ext(FEE, ctx)[self.sub_fee]
        self.mask_cache[key] = mask
        return mask

    def orders_mask(self, ctx: Ctx):
        key = ("ORD", ctx.key())
        if key in self.mask_cache:
            return self.mask_cache[key]
        mask = self.own_mask(ORD, ctx)[0].copy()
        for t, idx in ((CAL, self.ord_cal), (CUST, self.ord_cust), (CAMP, self.ord_camp), (ZIP, self.ord_zip)):
            if self.has_filter(t, ctx) or (t == ZIP and self.has_filter(ZA, ctx)):
                mask &= self.ext(t, ctx)[idx]
        self.mask_cache[key] = mask
        return mask

    def ol_mask(self, ctx: Ctx):
        key = ("OL", ctx.key())
        if key in self.mask_cache:
            return self.mask_cache[key]
        mask = self.own_mask(OL, ctx)[0].copy()
        if any(k[0] in (ORD, CAL, CUST, CAMP, ZIP, ZA) for k in ctx.filters):
            mask &= np.append(self.orders_mask(ctx), True)[self.ol_ord]
        if self.has_filter(PROD, ctx):
            mask &= self.ext(PROD, ctx)[self.ol_prod]
        self.mask_cache[key] = mask
        return mask

    def values(self, table, column, ctx):
        """VALUES(table[column]) as a list (None = BLANK, incl. the blank member when visible)."""
        mask, blank_ok = self.own_mask(table, ctx)
        s = self.tables[table][column][mask]
        vals = list(pd.unique(s.dropna()))
        if s.isna().any() or blank_ok:
            vals.append(None)
        return vals

    def selectedvalue(self, table, column, ctx, alt):
        v = self.values(table, column, ctx)
        return v[0] if len(v) == 1 else alt

    # ---------------- measure dispatch with memoisation
    def __call__(self, name, ctx: Ctx):
        key = (name, ctx.key())
        if key in self.cache:
            return self.cache[key]
        val = MEASURES[name](self, ctx)
        self.cache[key] = val
        return val

    # ---------------- reusable tables
    def fee_table(self, ctx):
        """FILTER(ADDCOLUMNS(VALUES('Fee Groups'[Monthly Fee]), n, p), n > 0) under ctx -> (fee, n, p) arrays."""
        key = ("feetab", ctx.key())
        if key in self.cache:
            return self.cache[key]
        c2 = ctx.set(col(SUBS, "Is 2004-05 Cohort"), F(1))
        mask = self.subs_mask(c2)
        nf = len(self.m.fee_groups)
        idx = self.sub_fee[mask]
        n = np.bincount(idx, minlength=nf + 1)[:nf]
        fy = np.bincount(idx, weights=self.s_fy[mask], minlength=nf + 1)[:nf]
        fee_mask, _ = self.own_mask(FEE, ctx)
        keep = fee_mask & (n > 0)
        fees = self.m.fee_groups["Monthly Fee"].to_numpy()[keep]
        nn = n[keep].astype(float)
        p = fy[keep] / nn
        res = (fees, nn, p)
        self.cache[key] = res
        return res

    def month_table(self, ctx):
        """ADDCOLUMNS(SUMMARIZE(OrderLines, Year, Month), @x = [Avg Unit Price], @y = [Units Sold]) under ctx."""
        key = ("monthtab", ctx.key())
        if key in self.cache:
            return self.cache[key]
        mask = self.ol_mask(ctx)
        y, mo = self.ol_year[mask], self.ol_month[mask]
        df = pd.DataFrame({"y": y, "m": mo, "p": self.ol_price[mask], "u": self.ol_units[mask]})
        g = df.groupby(["y", "m"]).agg(ps=("p", "sum"), pc=("p", "size"), u=("u", "sum")).reset_index()
        xs = np.array([f(fixed_avg(int(a), int(b))) for a, b in zip(g["ps"], g["pc"])], dtype=float)
        res = (xs, g["u"].to_numpy(dtype=float), g["y"].to_numpy(), g["m"].to_numpy())
        self.cache[key] = res
        return res

    def zip_rows(self, ctx):
        mask, _ = self.own_mask(ZIP, ctx)
        return mask

    def census(self, code):
        return self.z_vals[code]


# --------------------------------------------------------------------------- regression helpers
def linestx(x: np.ndarray, y: np.ndarray):
    """LINESTX(table, y, x) for one predictor: slope, intercept, R², standard error of slope."""
    n = len(x)
    mx, my = x.mean(), y.mean()
    sxx = ((x - mx) ** 2).sum()
    syy = ((y - my) ** 2).sum()
    sxy = ((x - mx) * (y - my)).sum()
    if sxx == 0:
        # LINESTX drops a constant predictor: slope 0, intercept = mean(y), R² 0, SE 0 (observed in Power BI)
        return dict(slope=0.0, intercept=float(my), r2=0.0, se=0.0)
    b1 = sxy / sxx
    b0 = my - b1 * mx
    sse = ((y - (b0 + b1 * x)) ** 2).sum()
    r2 = 1 - sse / syy
    se = math.sqrt(sse / (n - 2) / sxx) if n > 2 else float("nan")
    return dict(slope=b1, intercept=b0, r2=r2, se=se)


def centred(x: np.ndarray, y: np.ndarray):
    """Centred sufficient statistics exactly as written in the zip-level measures."""
    n = len(x)
    if n == 0:
        return dict(n=0)
    mx, my = x.sum() / n, y.sum() / n
    sxx = ((x - mx) ** 2).sum()
    syy = ((y - my) ** 2).sum()
    sxy = ((x - mx) * (y - my)).sum()
    b1 = divide(sxy, sxx)
    r2 = divide(sxy ** 2, sxx * syy)
    out = dict(n=n, b1=b1, b0=sub(my, mul(b1, mx)), r2=r2)
    inner = divide(syy * (1 - num(r2)), n - 2)
    out["se"] = math.sqrt(inner / sxx) if inner is not None and sxx else None
    return out


# --------------------------------------------------------------------------- measures
MEASURES = {}


def measure(name):
    def deco(fn):
        MEASURES[name] = fn
        return fn
    return deco


# ---- 00 Base
@measure("Subscriber Starts")
def _(e, c):
    n = int(e.subs_mask(c).sum())
    return n or None


@measure("Active Subscribers")
def _(e, c):
    return e("Subscriber Starts", c.set(col(SUBS, "IsActive"), F(1)))


@measure("Subscriber Stops")
def _(e, c):
    return e("Subscriber Starts", c.use_stop().set(col(SUBS, "StopDate"), (NOTBLANK,)))


@measure("Orders")
def _(e, c):
    return int(e.orders_mask(c).sum()) or None


@measure("Order Lines")
def _(e, c):
    return int(e.ol_mask(c).sum()) or None


@measure("Units Sold")
def _(e, c):
    m = e.ol_mask(c)
    return int(e.ol_units[m].sum()) if m.any() else None


@measure("Revenue")
def _(e, c):
    m = e.orders_mask(c)
    return Decimal(int(e.o_total[m].sum())) / SCALE if m.any() else None


@measure("Avg Unit Price")
def _(e, c):
    m = e.ol_mask(c)
    return fixed_avg(int(e.ol_price[m].sum()), int(m.sum()))


@measure("Households")
def _(e, c):
    m = e.zip_rows(c)
    v = e.z_hh[m]
    v = v[~np.isnan(v)]
    return int(v.sum()) if len(v) else None


@measure("Zips")
def _(e, c):
    return int(e.zip_rows(c).sum()) or None


@measure("First Start Date")
def _(e, c):
    return e.first_start


@measure("Last Start Date")
def _(e, c):
    return e.last_start


@measure("Last Order Date")
def _(e, c):
    return e.last_order


# ---- 02 Demand Rhythm
def _max_date(e, c):
    mask, _ = e.own_mask(CAL, c)
    d = e.m.calendar["Date"][mask]
    return None if d.empty else d.max().to_pydatetime()


def _ma(e, c, days):
    d = _max_date(e, c)
    if d is None:
        return None
    if not (d <= e("Last Start Date", c) and d >= e("First Start Date", c) + dt.timedelta(days=days - 1)):
        return None
    window = frozenset(pd.Timestamp(d - dt.timedelta(days=i)) for i in range(days))
    window = frozenset(x for x in window if x in e.cal_dates)
    c2 = c.remove(CAL).set(col(CAL, "Date"), (IN, window))  # DATESINPERIOD on the marked date table
    return divide(e("Subscriber Starts", c2), days)


@measure("Starts 7D MA")
def _(e, c):
    return _ma(e, c, 7)


@measure("Starts 28D MA")
def _(e, c):
    return _ma(e, c, 28)


@measure("Start Days")
def _(e, c):
    first, last = pd.Timestamp(e("First Start Date", c)), pd.Timestamp(e("Last Start Date", c))
    mask, _ = e.own_mask(CAL, c)
    d = e.m.calendar["Date"][mask]
    n = int(((d >= first) & (d <= last)).sum())
    return n or None


@measure("Avg Starts per Day")
def _(e, c):
    return divide(e("Subscriber Starts", c), e("Start Days", c))


@measure("DOW Index")
def _(e, c):
    base = c.allselected_col(col(CAL, "DOW")).allselected_col(col(CAL, "DOWint"))
    return divide(e("Avg Starts per Day", c), e("Avg Starts per Day", base))


@measure("Starts vs 7D MA %")
def _(e, c):
    if len(e.values(CAL, "Date", c)) != 1:
        return None
    ma = e("Starts 7D MA", c)
    return divide(sub(e("Subscriber Starts", c), ma), ma)


# ---- 03 Relationship Engine
def _code(e, c, axis):
    t, colname, default = (CX, "X Code", "pctBachelorsormore") if axis == "x" else (CY, "Y Code", "pctNumHHPubAssist")
    return e.selectedvalue(t, colname, c, default)


def _census_value(e, c, axis):
    if len(e.values(ZIP, "zcta5", c)) != 1:
        return None
    code = _code(e, c, axis)
    mask = e.zip_rows(c)
    v = e.census(code)[mask]
    v = v[~np.isnan(v)]
    return float(v.max()) if len(v) else None


@measure("Census X Value")
def _(e, c):
    return _census_value(e, c, "x")


@measure("Census Y Value")
def _(e, c):
    return _census_value(e, c, "y")


def _rel_stats(e, c):
    key = ("rel", c.key())
    if key in e.cache:
        return e.cache[key]
    cx, cy = _code(e, c, "x"), _code(e, c, "y")
    ca = c.allselected_table(ZIP)
    mask = e.zip_rows(ca)
    x, y = e.census(cx)[mask], e.census(cy)[mask]
    ok = ~np.isnan(x) & ~np.isnan(y)
    res = centred(x[ok], y[ok])
    e.cache[key] = res
    return res


def _rel(e, c, k):
    s = _rel_stats(e, c)
    if k == "n":
        return s["n"] or None
    return s[k] if s["n"] >= 3 else None


@measure("Fit n")
def _(e, c):
    return _rel(e, c, "n")


@measure("Fit Slope")
def _(e, c):
    return _rel(e, c, "b1")


@measure("Fit Intercept")
def _(e, c):
    return _rel(e, c, "b0")


@measure("Fit R²")
def _(e, c):
    return _rel(e, c, "r2")


@measure("Fit Slope SE")
def _(e, c):
    return _rel(e, c, "se")


@measure("Fit r")
def _(e, c):
    b1 = e("Fit Slope", c)
    return None if b1 is None else float(np.sign(b1)) * math.sqrt(num(e("Fit R²", c)))


@measure("Fit Slope t")
def _(e, c):
    return divide(e("Fit Slope", c), e("Fit Slope SE", c))


@measure("Fitted Y")
def _(e, c):
    x = e("Census X Value", c)
    if x is None or e("Census Y Value", c) is None:
        return None
    return add(e("Fit Intercept", c), mul(e("Fit Slope", c), x))


@measure("Residual Y")
def _(e, c):
    fy = e("Fitted Y", c)
    return None if fy is None else sub(e("Census Y Value", c), fy)


@measure("Title Relationship")
def _(e, c):
    return (e.selectedvalue(CY, "Y Variable", c, "% HH on public assistance") + " vs "
            + e.selectedvalue(CX, "X Variable", c, "% Bachelor's or more"))


# ---- 04 Penetration
@measure("Orders in Census Zips")
def _(e, c):
    zf = c.filters.get(col(ZIP, "zcta5"))
    nonblank = (NOTBLANK,)
    return e("Orders", c.keep(col(ZIP, "zcta5"), nonblank) if zf else c.set(col(ZIP, "zcta5"), nonblank))


@measure("Penetration")
def _(e, c):
    return divide(e("Orders in Census Zips", c), e("Households", c))


@measure("Orders per 1,000 HH")
def _(e, c):
    return mul(e("Penetration", c), 1000)


def _pen_universe(e, c, allselected=True):
    key = ("penu", allselected, c.key())
    if key in e.cache:
        return e.cache[key]
    code = _code(e, c, "x")
    ctx = c.allselected_table(ZIP) if allselected else c
    mask = e.zip_rows(ctx)
    hh, o, x = e.z_hh[mask], e.z_o[mask], e.census(code)[mask]
    ok = (np.nan_to_num(hh, nan=0) >= 1000) & (np.nan_to_num(o, nan=0) > 0) & ~np.isnan(x)
    res = (hh[ok], o[ok], x[ok])
    e.cache[key] = res
    return res


def _pen_stats(e, c):
    key = ("pens", c.key())
    if key in e.cache:
        return e.cache[key]
    hh, o, x = _pen_universe(e, c)
    res = centred(x, o / hh)
    e.cache[key] = res
    return res


@measure("Pen Model Zips")
def _(e, c):
    return _pen_stats(e, c)["n"] or None


@measure("Pen Fit Slope")
def _(e, c):
    s = _pen_stats(e, c)
    return s["b1"] if s["n"] >= 3 else None


@measure("Pen Fit Intercept")
def _(e, c):
    s = _pen_stats(e, c)
    return s["b0"] if s["n"] >= 3 else None


@measure("Pen Fit R²")
def _(e, c):
    s = _pen_stats(e, c)
    return s["r2"] if s["n"] >= 3 else None


def _pen_r2_for(e, c, code):
    return e("Pen Fit R²", c.set(col(CX, "X Code"), F(code)))


@measure("Pen R² Income")
def _(e, c):
    return _pen_r2_for(e, c, "MedianHHInc")


@measure("Pen R² Education")
def _(e, c):
    return _pen_r2_for(e, c, "pctBachelorsormore")


@measure("Pen R² Public Assistance")
def _(e, c):
    return _pen_r2_for(e, c, "pctNumHHPubAssist")


@measure("Expected Orders")
def _(e, c):
    b0, b1 = e("Pen Fit Intercept", c), e("Pen Fit Slope", c)
    if b1 is None:
        return None
    hh, o, x = _pen_universe(e, c, allselected=False)
    return float(((b0 + b1 * x) * hh).sum()) if len(x) else None


@measure("Model Orders")
def _(e, c):
    hh, o, x = _pen_universe(e, c, allselected=False)
    return int(o.sum()) if len(o) else None


@measure("Orders Residual")
def _(e, c):
    ex = e("Expected Orders", c)
    return None if ex is None else sub(e("Model Orders", c), ex)


@measure("Potential Orders")
def _(e, c):
    b0, b1 = e("Pen Fit Intercept", c), e("Pen Fit Slope", c)
    if b1 is None:
        return None
    hh, o, x = _pen_universe(e, c, allselected=False)
    return float(np.maximum(0, (b0 + b1 * x) * hh - o).sum()) if len(x) else None


@measure("Colour Orders Residual")
def _(e, c):
    r = e("Orders Residual", c)
    if r is None:
        return None
    return "#007C92" if r >= 0 else "#E60000"


# ---- 05 Price & Volume
def _price_fit(e, c, log=False):
    key = ("pfit", log, c.key())
    if key in e.cache:
        return e.cache[key]
    x, y, _, _ = e.month_table(c.allselected_table(CAL))
    if log:
        ok = (x > 0) & (y > 0)
        x, y = np.log(x[ok]), np.log(y[ok])
    # D1 (approved 14 Nov 2026): BLANK unless >= 3 months and the monthly average price varies
    res = (len(x), linestx(x, y) if len(x) >= 3 and x.max() > x.min() else None)
    e.cache[key] = res
    return res


def _pf(e, c, k, log=False):
    n, fit = _price_fit(e, c, log)
    return fit[k] if fit else None


@measure("Price Months")
def _(e, c):
    return _price_fit(e, c)[0] or None


@measure("Price Slope")
def _(e, c):
    return _pf(e, c, "slope")


@measure("Price Intercept")
def _(e, c):
    return _pf(e, c, "intercept")


@measure("Price R²")
def _(e, c):
    return _pf(e, c, "r2")


@measure("Price Slope SE")
def _(e, c):
    return _pf(e, c, "se")


@measure("Price Elasticity")
def _(e, c):
    return _pf(e, c, "slope", log=True)


@measure("Expected Units")
def _(e, c):
    b0, b1 = e("Price Intercept", c), e("Price Slope", c)
    if b1 is None:
        return None
    x, _, _, _ = e.month_table(c)
    return float((b0 + cur_mul(b1, x)).sum()) if len(x) else None  # b1 * [@x] is currency


@measure("Units Residual")
def _(e, c):
    ex = e("Expected Units", c)
    return None if ex is None else sub(e("Units Sold", c), ex)


def _book20(c):
    return c.remove(PROD).remove(CAL).set(col(PROD, "GroupName"), F("BOOK")).set(col(PROD, "FullPrice"), F(20 * SCALE))


@measure("Book $20 Price Slope")
def _(e, c):
    return e("Price Slope", _book20(c))


@measure("Book $20 Price R²")
def _(e, c):
    return e("Price R²", _book20(c))


@measure("Book $20 Elasticity")
def _(e, c):
    return e("Price Elasticity", _book20(c))


def _price_errors(e, c):
    b0, b1 = e("Price Intercept", c), e("Price Slope", c)
    if b1 is None:
        return None
    x, y, _, _ = e.month_table(c.allselected_table(CAL))
    return y - (b0 + cur_mul(b1, x)), y


@measure("Price RMSE")
def _(e, c):
    r = _price_errors(e, c)
    return None if r is None else math.sqrt(float((r[0] ** 2).mean()))


@measure("Price MAE")
def _(e, c):
    r = _price_errors(e, c)
    return None if r is None else float(np.abs(r[0]).mean())


@measure("Price MAPE")
def _(e, c):
    r = _price_errors(e, c)
    if r is None:
        return None
    ok = r[1] > 0
    return float((np.abs(r[0][ok]) / r[1][ok]).mean()) if ok.any() else None


# ---- 06 Fee & Retention
@measure("Cohort Subscribers")
def _(e, c):
    return e("Subscriber Starts", c.set(col(SUBS, "Is 2004-05 Cohort"), F(1)))


@measure("First-Year Stops")
def _(e, c):
    return e("Subscriber Starts", c.set(col(SUBS, "Is 2004-05 Cohort"), F(1)).set(col(SUBS, "Is First-Year Stop"), F(1)))


@measure("First-Year Stop Rate")
def _(e, c):
    return divide(e("First-Year Stops", c), e("Cohort Subscribers", c))


Z = 1.959963984540054


def _wilson(e, c, sign):
    n, p = e("Cohort Subscribers", c), e("First-Year Stop Rate", c)
    if not num(n) > 0:
        return None
    p = num(p)
    return (p + Z ** 2 / (2 * n) + sign * Z * math.sqrt(p * (1 - p) / n + Z ** 2 / (4 * n ** 2))) / (1 + Z ** 2 / n)


@measure("Stop Rate Wilson Low")
def _(e, c):
    return _wilson(e, c, -1)


@measure("Stop Rate Wilson High")
def _(e, c):
    return _wilson(e, c, +1)


def _fee_sel(e, c):
    return e.fee_table(c.allselected_table(FEE))


@measure("Fee Groups with Subscribers")
def _(e, c):
    return len(_fee_sel(e, c)[0]) or None


def _ols_fee(e, c):
    x, n, p = _fee_sel(e, c)
    return linestx(x, p) if len(x) >= 3 else None


@measure("OLS Fee Slope")
def _(e, c):
    r = _ols_fee(e, c)
    return r and r["slope"]


@measure("OLS Fee Intercept")
def _(e, c):
    r = _ols_fee(e, c)
    return r and r["intercept"]


@measure("OLS Fee R²")
def _(e, c):
    r = _ols_fee(e, c)
    return r and r["r2"]


def _wls_sums(e, c):
    x, w, p = _fee_sel(e, c)
    return dict(k=len(x), n=w.sum(), sx=(w * x).sum(), sy=(w * p).sum(), sxx=(w * x ** 2).sum(), sxy=(w * x * p).sum(),
                syy=(w * p ** 2).sum())


@measure("WLS Fee Slope")
def _(e, c):
    s = _wls_sums(e, c)
    if s["k"] < 3:
        return None
    return divide(s["n"] * s["sxy"] - s["sx"] * s["sy"], s["n"] * s["sxx"] - s["sx"] * s["sx"])


@measure("WLS Fee Intercept")
def _(e, c):
    s = _wls_sums(e, c)
    b1 = e("WLS Fee Slope", c)
    return None if b1 is None else divide(s["sy"] - s["sx"] * b1, s["n"])


@measure("WLS Fee R²")
def _(e, c):
    s = _wls_sums(e, c)
    if s["k"] < 3:
        return None
    return divide((s["n"] * s["sxy"] - s["sx"] * s["sy"]) ** 2,
                  (s["n"] * s["sxx"] - s["sx"] * s["sx"]) * (s["n"] * s["syy"] - s["sy"] * s["sy"]))


@measure("Stop Rate per $10 Fee")
def _(e, c):
    return mul(e("WLS Fee Slope", c), 10)


def _expected_rate(e, c, which):
    b0, b1 = e(f"{which} Fee Intercept", c), e(f"{which} Fee Slope", c)
    if b1 is None:
        return None
    x, n, _ = e.fee_table(c)
    return divide(float((n * (num(b0) + b1 * x)).sum()), float(n.sum()) if len(n) else None)


@measure("Expected Stop Rate (WLS)")
def _(e, c):
    return _expected_rate(e, c, "WLS")


@measure("Expected Stop Rate (OLS)")
def _(e, c):
    return _expected_rate(e, c, "OLS")


@measure("Fee Residual")
def _(e, c):
    ex = e("Expected Stop Rate (WLS)", c)
    return None if ex is None else sub(e("First-Year Stop Rate", c), ex)


@measure("Avg Cohort Fee")
def _(e, c):
    m = e.subs_mask(c.set(col(SUBS, "Is 2004-05 Cohort"), F(1)))
    v = e.s_fee[m]
    v = v[~np.isnan(v)]
    return float(v.mean()) if len(v) else None


@measure("Small Fee Group Flag")
def _(e, c):
    n = e("Cohort Subscribers", c)
    if len(e.values(FEE, "Monthly Fee", c)) == 1 and num(n) > 0:
        return 1 if n < 100 else 0
    return None


# ---- 07 Model Quality (deciles)
def _decile_table(e, c):
    key = ("dec", c.key())
    if key in e.cache:
        return e.cache[key]
    b0, b1 = e("Price Intercept", c), e("Price Slope", c)
    x, y, _, _ = e.month_table(c.allselected_table(CAL))
    if b1 is None:
        e.cache[key] = None
        return None
    ev = b0 + cur_mul(b1, x)
    n = len(ev)
    rank = np.array([1 + int((ev > v).sum()) for v in ev])  # RANKX ... DESC, SKIP
    q, r = divmod(n, 10)
    d = np.where(rank <= r * (q + 1), np.ceil(rank / (q + 1)), r + np.ceil((rank - r * (q + 1)) / q) if q else 0)
    res = (n, d, y, ev)
    e.cache[key] = res
    return res


def _decile(e, c, what):
    t = _decile_table(e, c)
    sel = e.selectedvalue(DEC, "Decile", c, None)
    if t is None or sel is None or t[0] < 10:
        return None
    n, d, y, ev = t
    k = d == sel
    if what == "n":
        return int(k.sum()) or None
    if not k.any():
        return None
    return float((y if what == "y" else ev)[k].mean())


@measure("Decile Months")
def _(e, c):
    return _decile(e, c, "n")


@measure("Decile Actual Units")
def _(e, c):
    return _decile(e, c, "y")


@measure("Decile Expected Units")
def _(e, c):
    return _decile(e, c, "e")


@measure("Lift Top vs Bottom Decile")
def _(e, c):
    return divide(e("Decile Actual Units", c.set(col(DEC, "Decile"), F(1))),
                  e("Decile Actual Units", c.set(col(DEC, "Decile"), F(10))))


# ---- 08 Scenario
@measure("Fee Change Value")
def _(e, c):
    return e.selectedvalue(FCH, "Fee Change", c, 0)


@measure("Scenario Avg Fee")
def _(e, c):
    return add(e("Avg Cohort Fee", c), e("Fee Change Value", c))


@measure("Scenario Stop Rate")
def _(e, c):
    ex = e("Expected Stop Rate (WLS)", c)
    return None if ex is None else add(ex, mul(e("WLS Fee Slope", c), e("Fee Change Value", c)))


@measure("Scenario Extra Stops")
def _(e, c):
    b1 = e("WLS Fee Slope", c)
    return None if b1 is None else mul(mul(b1, e("Fee Change Value", c)), e("Cohort Subscribers", c))


@measure("Scenario Revenue at Risk")
def _(e, c):
    x = e("Scenario Extra Stops", c)
    return None if x is None else mul(mul(max(0, x), e("Scenario Avg Fee", c)), 12)


@measure("Scenario Net Fee Revenue Change")
def _(e, c):
    n, fee, d = e("Cohort Subscribers", c), e("Avg Cohort Fee", c), e("Fee Change Value", c)
    p0, p1 = e("Expected Stop Rate (WLS)", c), e("Scenario Stop Rate", c)
    if p1 is None:
        return None
    return mul(12, sub(mul(mul(n, sub(1, p1)), add(fee, d)), mul(mul(n, sub(1, p0)), fee)))


def _observed_fees(e, c):
    x, n, _ = _fee_sel(e, c)
    return x[n >= 100]


@measure("Observed Fee Min")
def _(e, c):
    v = _observed_fees(e, c)
    return float(v.min()) if len(v) else None


@measure("Observed Fee Max")
def _(e, c):
    v = _observed_fees(e, c)
    return float(v.max()) if len(v) else None


@measure("Scenario In Range")
def _(e, c):
    fv = e("Scenario Avg Fee", c)
    if fv is None:
        return None
    return 1 if (fv >= num(e("Observed Fee Min", c)) and fv <= num(e("Observed Fee Max", c))) else 0


# ---- 01 Narrative
@measure("Data As Of")
def _(e, c):
    return ("Subscribers to " + fmt(e("Last Start Date", c), "d mmm yyyy") + "  |  Orders to "
            + fmt(e("Last Order Date", c), "d mmm yyyy"))


@measure("Headline Demand")
def _(e, c):
    base = c.allselected_col(col(CAL, "DOW"))
    rows = []
    for d in e.values(CAL, "DOW", base):
        i = e("DOW Index", base.set(col(CAL, "DOW"), F(d)))
        if i is not None and d is not None:
            rows.append((d, i))
    if len(rows) <= 1:
        return None
    hi = max(r[1] for r in rows)
    lo = min(r[1] for r in rows)
    top_d = max(r[0] for r in rows if r[1] == hi)
    low_d = max(r[0] for r in rows if r[1] == lo)
    return (f"Starts peak on {top_d} at {fmt(hi, '0.00')}x an average day and dip on {low_d} at {fmt(lo, '0.00')}x.")


@measure("Headline Relationship")
def _(e, c):
    r2 = e("Fit R²", c)
    if r2 is None:
        return None
    verdict = ("a strong straight-line relationship." if r2 >= 0.3 else
               "a moderate relationship; check the shape before acting." if r2 >= 0.1 else
               "no useful straight line; do not use it to target.")
    return (e("Title Relationship", c) + ": R² " + fmt(r2, "0.000") + " across " + fmt(e("Fit n", c), "#,0")
            + " zips — " + verdict)


@measure("Headline Penetration")
def _(e, c):
    return ("Education explains " + fmt(e("Pen R² Education", c), "0%") + " and income " + fmt(e("Pen R² Income", c), "0%")
            + " of zip-level order penetration; public assistance only " + fmt(e("Pen R² Public Assistance", c), "0%") + ".")


@measure("Headline Price")
def _(e, c):
    s = e("Book $20 Price Slope", c)
    return ("For $20 books, each $1 lower average price is associated with " + fmt(None if s is None else -s, "0.0")
            + " more units a month (R² " + fmt(e("Book $20 Price R²", c), "0.00") + ", elasticity "
            + fmt(e("Book $20 Elasticity", c), "0.00") + ") — a weak signal.")


@measure("Headline Fee")
def _(e, c):
    return ("Each extra $10 of monthly fee is associated with " + fmt(mul(e("WLS Fee Slope", c), 1000), "0.0")
            + " points higher first-year stop rate (weighted R² " + fmt(e("WLS Fee R²", c), "0.00") + " vs "
            + fmt(e("OLS Fee R²", c), "0.000") + " unweighted).")


@measure("Headline Scenario")
def _(e, c):
    d = e("Fee Change Value", c)
    if d == 0:
        return "Select a fee change to see its expected effect on first-year stops and fee revenue."
    s = ("A " + fmt(d, "+$0;-$0") + " fee change implies " + fmt(e("Scenario Extra Stops", c), "+#,0;-#,0")
         + " first-year stops and an indicative net fee revenue change of "
         + fmt(e("Scenario Net Fee Revenue Change", c), "+$#,0;-$#,0") + " a year.")
    return s + (" WARNING: outside the observed fee range." if e("Scenario In Range", c) == 0 else "")


# ---- 10 Python Results (Phase 4)
def _sum_col(e, table, column, c):
    mask, _ = e.own_mask(table, c)
    v = e.tables[table][column][mask].astype("float64").dropna()
    return float(v.sum()) if len(v) else None


def _count(e, table, c):
    mask, _ = e.own_mask(table, c)
    return int(mask.sum()) or None


@measure("Zip Expected Orders (Model)")
def _(e, c):
    return _sum_col(e, ZA, "Expected Orders", c)


@measure("Zip Actual Orders (Scored)")
def _(e, c):
    m = e.zip_rows(c.keep(col(ZA, "Scored"), F(True)))
    v = e.z_o[m]
    v = v[~np.isnan(v)]
    return int(v.sum()) if len(v) else None


@measure("Zip Potential Orders (Model)")
def _(e, c):
    return _sum_col(e, ZA, "Potential Orders", c)


@measure("Zip Actual vs Expected")
def _(e, c):
    return divide(e("Zip Actual Orders (Scored)", c), e("Zip Expected Orders (Model)", c))


@measure("High-Potential Zips")
def _(e, c):
    return _count(e, ZA, c.keep(col(ZA, "Tier"), F("High potential")))


@measure("High-Potential Share of Gap")
def _(e, c):
    base = c.copy()
    base.filters = {k: v for k, v in base.filters.items() if k not in (col(ZA, "Tier"), col(ZA, "Tier Sort"))}
    return divide(e("Zip Potential Orders (Model)", c.keep(col(ZA, "Tier"), F("High potential"))),
                  e("Zip Potential Orders (Model)", base))


@measure("Share of National Gap")
def _(e, c):
    return divide(e("Zip Potential Orders (Model)", c), e("Zip Potential Orders (Model)", c.remove(ZIP).remove(ZA)))


@measure("EB Stop Rate")
def _(e, c):
    if len(e.values(FA, "Monthly Fee", c)) != 1:
        return None
    return _max_col(e, FA, "EB Stop Rate", c)


def _max_col(e, table, column, c):
    mask, _ = e.own_mask(table, c)
    v = e.tables[table][column][mask].astype("float64").dropna()
    return float(v.max()) if len(v) else None


@measure("Result Value")
def _(e, c):
    return _sum_col(e, BFR, "Value", c)


@measure("Result X")
def _(e, c):
    return _sum_col(e, BFR, "X Value", c)


@measure("Coefficient")
def _(e, c):
    return _sum_col(e, MC, "Estimate", c)


@measure("Hypotheses Supported")
def _(e, c):
    return (_count(e, BFT, c.keep(col(BFT, "Verdict"), F("Supported"))) or 0)


@measure("Hypotheses Tested")
def _(e, c):
    return _count(e, BFT, c)


@measure("Colour Verdict")
def _(e, c):
    return {"Supported": "#007C92", "Partly supported": "#E69F00", "Rejected": "#E60000"}.get(e.selectedvalue(BFT, "Verdict", c, None))


@measure("Headline Hypotheses")
def _(e, c):
    n = e("Hypotheses Tested", c)
    if not num(n) > 0:
        return None
    s_ = e("Hypotheses Supported", c)
    p_ = _count(e, BFT, c.keep(col(BFT, "Verdict"), F("Partly supported"))) or 0
    r_ = _count(e, BFT, c.keep(col(BFT, "Verdict"), F("Rejected"))) or 0
    return (f"{fmt(s_, '0')} of {fmt(n, '0')} hypotheses supported, {fmt(p_, '0')} partly supported, "
            f"{fmt(r_, '0')} rejected under rules fixed before the analysis.")


@measure("Headline Market Potential")
def _(e, c):
    gap = e("Zip Potential Orders (Model)", c)
    if not num(gap) > 0:
        return None
    return (fmt(e("High-Potential Zips", c), "#,0") + " High-potential zips hold " + fmt(e("High-Potential Share of Gap", c), "0%")
            + " of a " + fmt(gap, "#,0") + "-order gap (" + fmt(e("Share of National Gap", c), "0%") + " of the national gap); zips in view order "
            + fmt(e("Zip Actual vs Expected", c), "0%") + " of what their profile predicts.")


# --------------------------------------------------------------------------- SUMMARIZECOLUMNS
def _norm_filter_value(table, column, v):
    if isinstance(v, str) and len(v) == 10 and v[4] == "-" and v[7] == "-":
        return pd.Timestamp(v)
    if (table, column) in ((PROD, "FullPrice"),):
        return int(round(v * SCALE))
    if (table, column) == (FEE, "Monthly Fee"):
        return float(v)
    return v


def summarizecolumns(e: Engine, case: dict) -> pd.DataFrame:
    outer = {}
    for t, cname, vals in case["filters"]:
        outer[(t, cname)] = (IN, frozenset(_norm_filter_value(t, cname, v) for v in vals))
    base = Ctx(outer, outer)
    # candidate group rows: existing combinations per table (auto-exist with same-table filters) + blank member
    per_table = {}
    for t, cname in case["group"]:
        per_table.setdefault(t, []).append(cname)
    combos = [dict()]
    for t, cols in per_table.items():
        mask, blank_ok = e.own_mask(t, base)
        df = e.tables[t].loc[mask, cols].drop_duplicates()
        rows = [dict(zip([(t, c) for c in cols], r)) for r in df.itertuples(index=False, name=None)]
        rows = [{k: (None if (v is pd.NA or (isinstance(v, float) and np.isnan(v)) or v is pd.NaT) else v) for k, v in r.items()}
                for r in rows]
        if blank_ok:
            blank = {(t, c): None for c in cols}
            if blank not in rows:
                rows.append(blank)
        combos = [{**a, **b} for a in combos for b in rows]
    out = []
    for combo in combos:
        ctx = base
        for k, v in combo.items():
            ctx = ctx.set(k, F(v))
        vals = {m: e(m, ctx) for m in case["measures"]}
        if case["group"] and all(v is None for v in vals.values()):
            continue
        keys = {f"{t}[{c}]": (Decimal(int(v)) / SCALE if (t, c) == (PROD, "FullPrice") and v is not None else v)
                for (t, c), v in combo.items()}
        out.append({**keys, **vals})
    return pd.DataFrame(out)
