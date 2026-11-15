"""Reading the offline extracts, parquet layers, and checksummed CSV exports."""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from .config import DATA, OUT, RAW


def read_raw(table: str, columns: dict[str, str]) -> pd.DataFrame:
    """Read _Data/raw/<table>.tsv. `columns` maps name -> 'str' | 'int' | 'float' | 'date'.
    Empty text stays "" (as in the semantic model); empty numbers/dates become missing."""
    df = pd.read_csv(RAW / f"{table}.tsv", sep="\t", usecols=list(columns), dtype=str, keep_default_na=False, quoting=3)
    for c, kind in columns.items():
        if kind == "str":
            continue
        s = df[c].replace("", np.nan)
        if kind == "date":
            df[c] = pd.to_datetime(s)
        elif kind == "int":
            df[c] = s.astype("float64").astype("Int64")
        else:
            df[c] = s.astype("float64")
    return df


def save_layer(df: pd.DataFrame, name: str) -> Path:
    p = DATA / f"{name}.parquet"
    df.to_parquet(p, index=False)
    return p


def load_layer(name: str) -> pd.DataFrame:
    return pd.read_parquet(DATA / f"{name}.parquet")


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().upper()


def export_csv(df: pd.DataFrame, name: str) -> Path:
    """UTF-8 CSV with ISO dates for Power BI; records rows and SHA-256 in outputs/_manifest.csv."""
    p = OUT / f"{name}.csv"
    out = df.copy()
    for c in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[c]):
            out[c] = out[c].dt.strftime("%Y-%m-%d")
    out.to_csv(p, index=False, encoding="utf-8", float_format="%.10g")
    man_p = OUT / "_manifest.csv"
    man = pd.read_csv(man_p) if man_p.exists() else pd.DataFrame(columns=["file", "rows", "columns", "bytes", "sha256", "written_utc"])
    man = man[man["file"] != p.name]
    row = dict(file=p.name, rows=len(df), columns=df.shape[1], bytes=p.stat().st_size, sha256=sha256(p),
               written_utc=datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S"))
    man = pd.concat([man, pd.DataFrame([row])], ignore_index=True).sort_values("file")
    man.to_csv(man_p, index=False)
    return p


def dax_reference(case_id: str) -> pd.DataFrame:
    """Power BI reference results saved by _DaxValidation/run_reference.ps1 (for reconciliation)."""
    from .config import DAXREF
    types = json.loads((DAXREF / f"{case_id}.types.json").read_text(encoding="utf-8-sig"))
    df = pd.read_csv(DAXREF / f"{case_id}.csv", keep_default_na=False, na_values=[""])
    df.columns = [c[1:-1] if c.startswith("[") else c for c in df.columns]
    return df
