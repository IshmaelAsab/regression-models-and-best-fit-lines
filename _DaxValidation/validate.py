"""Reconcile Power BI reference results (reference\\*.csv) with the Python engine, cell by cell.

Tolerance: |python - powerbi| <= 1e-9 * max(|python|, |powerbi|) + 1e-12 for numbers (relative 1e-9 with a
1e-12 absolute floor for values that are mathematically zero); exact equality for text, dates and BLANK.
"""
from __future__ import annotations

import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

import numpy as np
import pandas as pd

from dax_engine import Engine, summarizecolumns
from grains import CASES

HERE = Path(__file__).resolve().parent
REF = HERE / "reference"
REL_TOL, ABS_TOL = 1e-9, 1e-12
# Measures defined as a difference of two larger quantities: tolerance is relative to the larger operand,
# because cancellation leaves the result with the operands' absolute rounding error.
OPERANDS = {
    "Units Residual": ["Units Sold", "Expected Units"],
    "Orders Residual": ["Model Orders", "Expected Orders"],
    "Fee Residual": ["First-Year Stop Rate", "Expected Stop Rate (WLS)"],
    "Residual Y": ["Census Y Value", "Fitted Y"],
}


def parse_csv_line(line: str) -> list:
    """Fields written by run_reference.ps1: "quoted" = text, bare empty = BLANK, bare = number/date."""
    out, i, n = [], 0, len(line)
    while i <= n:
        if i < n and line[i] == '"':
            j, buf = i + 1, []
            while True:
                k = line.index('"', j)
                buf.append(line[j:k])
                if k + 1 < n and line[k + 1] == '"':
                    buf.append('"')
                    j = k + 2
                    continue
                i = k + 2
                break
            out.append(("s", "".join(buf)))
        else:
            k = line.find(",", i)
            k = n if k == -1 else k
            tok = line[i:k]
            out.append(("b", None) if tok == "" else ("v", tok))
            i = k + 1
    return out


def load_reference(case_id: str) -> tuple[list, list, dict]:
    text = (REF / f"{case_id}.csv").read_text(encoding="utf-8")
    types = json.loads((REF / f"{case_id}.types.json").read_text(encoding="utf-8-sig"))
    lines = [ln for ln in text.splitlines() if ln]
    header = [v for _, v in parse_csv_line(lines[0])]
    rows = [parse_csv_line(ln) for ln in lines[1:]]
    return header, rows, types


def convert(kind, raw, dtype):
    if kind == "b":
        return None
    if kind == "s":
        return raw
    if dtype == "DateTime":
        return dt.datetime.fromisoformat(raw)
    if dtype in ("Int64", "Int32", "Int16", "Byte"):
        return int(raw)
    if dtype == "Decimal":
        return Decimal(raw)
    if dtype == "Boolean":
        return raw == "true"
    return float(raw)


def key_of(v):
    """Normalise a group value for row matching (BLANK -> None, numbers -> float, dates -> ISO)."""
    v = to_py(v)
    if v is None:
        return None
    if isinstance(v, (pd.Timestamp, dt.datetime)):
        return pd.Timestamp(v).isoformat()
    if isinstance(v, (int, float, np.integer, np.floating, Decimal)):
        return round(float(v), 9)
    return str(v)


def to_py(v):
    if v is None or v is pd.NaT or (isinstance(v, (float, np.floating)) and np.isnan(v)):
        return None
    if isinstance(v, (np.integer,)):
        return int(v)
    if isinstance(v, (np.floating,)):
        return float(v)
    if isinstance(v, pd.Timestamp):
        return v.to_pydatetime()
    return v


def same(a, b, scale: float = 0.0) -> tuple[bool, float | None]:
    """(match, abs difference) for a Power BI value a and a Python value b; `scale` = operand magnitude."""
    a, b = to_py(a), to_py(b)
    if a is None or b is None:
        return (a is None and b is None), None
    if isinstance(a, str) or isinstance(b, str):
        return a == b, None
    if isinstance(a, dt.datetime) or isinstance(b, dt.datetime):
        return pd.Timestamp(a) == pd.Timestamp(b), None
    fa, fb = float(a), float(b)
    if isinstance(a, Decimal) and isinstance(b, Decimal):
        d = abs(a - b)
        return d == 0, float(d)
    d = abs(fa - fb)
    return d <= REL_TOL * max(abs(fa), abs(fb), scale) + ABS_TOL, d


def reconcile(engine: Engine, case: dict) -> tuple[pd.DataFrame, dict]:
    header, rows, types = load_reference(case["id"])
    gcols = [f"{t}[{c}]" for t, c in case["group"]]
    ref = []
    for r in rows:
        rec = {}
        for h, (kind, raw) in zip(header, r):
            name = h[1:-1] if h.startswith("[") else h
            rec[name] = convert(kind, raw, types.get(h))
        ref.append(rec)
    py = summarizecolumns(engine, case)
    py_rows = {tuple(key_of(r.get(g)) for g in gcols): r for r in py.to_dict("records")}
    ref_rows = {tuple(key_of(r.get(g)) for g in gcols): r for r in ref}
    cells = []
    for k in sorted(set(py_rows) | set(ref_rows), key=lambda t: tuple("" if v is None else str(v) for v in t)):
        pr, rr = py_rows.get(k), ref_rows.get(k)
        for m in case["measures"]:
            if rr is None or pr is None:
                cells.append(dict(case=case["id"], key=json.dumps(k), measure=m, powerbi=None if rr is None else rr.get(m),
                                  python=None if pr is None else pr.get(m), passed=False, abs_diff=None,
                                  note="row only in " + ("Python" if rr is None else "Power BI")))
                continue
            scale = max([abs(float(to_py(rr.get(o)) or 0)) for o in OPERANDS.get(m, []) if o in rr] or [0.0])
            ok, d = same(rr.get(m), pr.get(m), scale)
            cells.append(dict(case=case["id"], key=json.dumps(k), measure=m, powerbi=rr.get(m), python=pr.get(m),
                              passed=ok, abs_diff=d, note=""))
    df = pd.DataFrame(cells)
    summary = dict(case=case["id"], description=case["desc"], powerbi_rows=len(ref_rows), python_rows=len(py_rows),
                   cells=len(df), passed=int(df["passed"].sum()), failed=int((~df["passed"]).sum()))
    return df, summary


def run_all(engine: Engine, case_ids=None):
    details, summaries = [], []
    for case in CASES:
        if case_ids and case["id"] not in case_ids:
            continue
        d, s = reconcile(engine, case)
        details.append(d)
        summaries.append(s)
    return pd.concat(details, ignore_index=True), pd.DataFrame(summaries)
