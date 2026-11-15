"""Execute 00_dax_validation.ipynb top to bottom with this Python interpreter (outputs embedded in place).

Run:  python run_notebook.py
A project-local kernelspec (.jupyter\\kernels\\bfl-py312) is used, so no user-level Jupyter settings change.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
KDIR = HERE / ".jupyter" / "kernels" / "bfl-py312"
KDIR.mkdir(parents=True, exist_ok=True)
(KDIR / "kernel.json").write_text(json.dumps({
    "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
    "display_name": "Python 3.12 (Best-Fit Line)", "language": "python"}), encoding="utf-8")
env = dict(os.environ, JUPYTER_PATH=str(HERE / ".jupyter"), PYTHONWARNINGS="ignore", PYDEVD_DISABLE_FILE_VALIDATION="1")
nb = sys.argv[1] if len(sys.argv) > 1 else "00_dax_validation.ipynb"
cmd = [sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute", "--inplace",
       "--ExecutePreprocessor.kernel_name=bfl-py312", "--ExecutePreprocessor.timeout=3600", str(HERE / nb)]
sys.exit(subprocess.call(cmd, cwd=HERE, env=env))
