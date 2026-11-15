"""Regenerate and execute the notebooks top to bottom, each in a fresh kernel, embedding outputs.

Run:  python run_notebooks.py            (all notebooks 01-09)
      python run_notebooks.py 03 05      (selected notebooks)
      python run_notebooks.py --clean    (delete generated layers, outputs and images first, then run all)
Uses a project-local kernelspec (.jupyter/kernels/bfl-py312) pointing at this interpreter.
"""
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
BUILD = HERE / "_build"
KDIR = HERE / ".jupyter" / "kernels" / "bfl-py312"
KDIR.mkdir(parents=True, exist_ok=True)
(KDIR / "kernel.json").write_text(json.dumps({
    "argv": [sys.executable, "-m", "ipykernel_launcher", "-f", "{connection_file}"],
    "display_name": "Python 3.12 (Best-Fit Line)", "language": "python"}), encoding="utf-8")
env = dict(os.environ, JUPYTER_PATH=str(HERE / ".jupyter"), PYTHONPATH=str(HERE), PYDEVD_DISABLE_FILE_VALIDATION="1")

args = [a for a in sys.argv[1:] if not a.startswith("--")]
if "--clean" in sys.argv:
    for d in ("_Data", "outputs", "images"):
        for p in (HERE / d).glob("*"):
            p.unlink() if p.is_file() else shutil.rmtree(p)
    print("cleaned _Data, outputs, images")

sys.path.insert(0, str(BUILD))
defs = sorted(BUILD.glob("nb[0-9][0-9]_*.py"))
if args:
    defs = [d for d in defs if d.name[2:4] in args]
failed = []
for d in defs:
    spec = importlib.util.spec_from_file_location(d.stem, d)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    path = mod.nb.write()
    t = time.time()
    r = subprocess.run([sys.executable, "-m", "jupyter", "nbconvert", "--to", "notebook", "--execute", "--inplace",
                        "--ExecutePreprocessor.kernel_name=bfl-py312", "--ExecutePreprocessor.timeout=3600", str(path)],
                       cwd=HERE, env=env, capture_output=True, text=True)  # run() drains both pipes (no deadlock)
    print(f"{path.name}: {'OK' if r.returncode == 0 else 'FAILED'} in {time.time() - t:.0f}s", flush=True)
    if r.returncode:
        failed.append(path.name)
        print(r.stderr[-3000:])
sys.exit(1 if failed else 0)
