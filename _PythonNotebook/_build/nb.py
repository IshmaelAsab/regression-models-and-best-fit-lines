"""Tiny notebook writer used by the _build/nbNN_*.py definitions."""
from pathlib import Path

import nbformat as nbf

NBDIR = Path(__file__).resolve().parents[1]

SETUP = """
import warnings
warnings.filterwarnings("ignore", category=FutureWarning)
import numpy as np, pandas as pd, matplotlib.pyplot as plt
from IPython.display import Markdown, display
from bflib import config, io, prep, regress as rg, report, viz
from bflib.config import *
viz.setup()
pd.set_option("display.width", 200); pd.set_option("display.max_columns", 30); pd.set_option("display.float_format", lambda v: f"{v:,.6g}")
"""


class Notebook:
    def __init__(self, filename: str):
        self.filename = filename
        self.cells = []

    def md(self, text: str):
        self.cells.append(nbf.v4.new_markdown_cell(text.strip()))

    def code(self, text: str):
        self.cells.append(nbf.v4.new_code_cell(text.strip()))

    def write(self):
        nb = nbf.v4.new_notebook()
        nb.metadata["kernelspec"] = {"name": "bfl-py312", "display_name": "Python 3.12 (Best-Fit Line)", "language": "python"}
        nb.metadata["language_info"] = {"name": "python"}
        nb.cells = self.cells
        nbf.write(nb, NBDIR / self.filename)
        return NBDIR / self.filename
