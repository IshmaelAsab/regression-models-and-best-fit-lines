"""Hypothesis register shared by all notebooks (collected into outputs/bf_test_results.csv by notebook 09)."""
from __future__ import annotations

import json

import pandas as pd

from .config import DATA

REGISTER = DATA / "hypothesis_register.json"


def record(hid: str, pillar: str, hypothesis: str, rule: str, evidence: dict, verdict: str, caveat: str, notebook: str):
    reg = json.loads(REGISTER.read_text(encoding="utf-8")) if REGISTER.exists() else {}
    reg[hid] = dict(id=hid, pillar=pillar, hypothesis=hypothesis, decision_rule=rule,
                    evidence=json.dumps({k: (round(v, 6) if isinstance(v, float) else v) for k, v in evidence.items()}),
                    verdict=verdict, caveat=caveat, notebook=notebook)
    REGISTER.write_text(json.dumps(reg, indent=1), encoding="utf-8")
    return pd.DataFrame([reg[hid]])[["id", "verdict", "decision_rule", "evidence"]]


def register() -> pd.DataFrame:
    reg = json.loads(REGISTER.read_text(encoding="utf-8")) if REGISTER.exists() else {}
    return pd.DataFrame(sorted(reg.values(), key=lambda r: int(r["id"][1:])))
