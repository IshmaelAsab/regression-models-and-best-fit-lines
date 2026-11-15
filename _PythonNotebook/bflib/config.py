"""Project paths, constants and the validated colour palette."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
NB = ROOT / "_PythonNotebook"
RAW = ROOT / "_Data" / "raw"
DATA = NB / "_Data"          # parquet layers
OUT = NB / "outputs"         # CSV exports for Power BI
IMG = NB / "images"          # figures, NN_name.png
DAXREF = ROOT / "_DaxValidation" / "reference"
for _p in (DATA, OUT, IMG):
    _p.mkdir(parents=True, exist_ok=True)

SEED = 20261114

# Definitions approved in the plan (Q4, Q7, Q8)
COHORT_START, COHORT_END = "2004-01-01", "2005-12-31"
FIRST_YEAR_DAYS = 365
MIN_HOUSEHOLDS = 1000
SMALL_GROUP = 100

# Okabe-Ito categorical order (validated: CVD dE >= 9.6, normal-vision dE >= 20; contrast WARN -> labels/legends always)
BLUE, ORANGE, GREEN, VERMILLION, SKY, PURPLE = "#0072B2", "#E69F00", "#009E73", "#D55E00", "#56B4E9", "#CC79A7"
CATEGORICAL = [BLUE, ORANGE, GREEN, VERMILLION, SKY, PURPLE]
GREY, LIGHT_GREY, INK, MUTED = "#8C8C8C", "#D9D9D9", "#262626", "#595959"
ALERT_RED = "#E60000"       # reserved for alerts / the line management should not trust
FAVOURABLE_TEAL = "#007C92"  # reserved for favourable / recommended
