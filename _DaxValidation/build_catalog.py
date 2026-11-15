"""Parse the saved TMDL (not the live model) into measures_catalog.json / .csv.

Run:  python build_catalog.py
Reads ..\\PBIReport.SemanticModel\\definition\\tables\\_Measures.tmdl and writes the catalogue next to this file.
"""
import csv
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
TMDL = HERE.parent / "PBIReport.SemanticModel" / "definition" / "tables" / "_Measures.tmdl"


def parse_measures(text: str) -> list[dict]:
    lines = text.splitlines()
    out, i, desc = [], 0, []
    while i < len(lines):
        line = lines[i]
        if line.startswith("\t///"):
            desc.append(line[4:].strip())
            i += 1
            continue
        m = re.match(r"^\tmeasure (?:'((?:[^']|'')+)'|([^=]+?)) =\s*(.*)$", line)
        if not m:
            if not line.startswith("\t\t"):
                desc = []
            i += 1
            continue
        name = (m.group(1) or m.group(2)).replace("''", "'").strip()
        first = m.group(3).strip()
        expr_lines, props = [], {}
        i += 1
        if first == "```":
            while not lines[i].strip().startswith("```"):
                expr_lines.append(lines[i][3:] if lines[i].startswith("\t\t\t") else lines[i].strip())
                i += 1
            i += 1
        elif first:
            expr_lines.append(first)
        # continuation lines of a multi-line expression (indented 3 tabs) then properties (2 tabs)
        while i < len(lines) and lines[i].startswith("\t\t\t"):
            expr_lines.append(lines[i][3:])
            i += 1
        while i < len(lines) and lines[i].startswith("\t\t") and not lines[i].startswith("\t\t\t"):
            p = lines[i].strip()
            if ":" in p:
                k, v = p.split(":", 1)
                props[k.strip()] = v.strip()
            elif p:
                props[p] = True
            i += 1
        out.append({
            "name": name,
            "folder": props.get("displayFolder", ""),
            "format": props.get("formatString", ""),
            "hidden": bool(props.get("isHidden", False)),
            "description": " ".join(desc),
            "expression": "\n".join(expr_lines).strip(),
        })
        desc = []
    return out


def main(tmdl: Path = TMDL) -> None:
    """Default: the saved project TMDL. A path (file or exported TMDL folder) may be passed for a pre-save check."""
    tmdl = Path(tmdl)
    if tmdl.is_dir():
        tmdl = next(p for p in tmdl.rglob("_Measures.tmdl"))
    measures = parse_measures(tmdl.read_text(encoding="utf-8"))
    (HERE / "measures_catalog.json").write_text(json.dumps(measures, indent=1, ensure_ascii=False), encoding="utf-8")
    with open(HERE / "measures_catalog.csv", "w", newline="", encoding="utf-8") as fh:
        w = csv.DictWriter(fh, fieldnames=list(measures[0]))
        w.writeheader()
        w.writerows(measures)
    folders = {}
    for m in measures:
        folders[m["folder"]] = folders.get(m["folder"], 0) + 1
    print(f"{len(measures)} measures from {tmdl}")
    for f, n in sorted(folders.items()):
        print(f"  {f}: {n}")
    missing = [m["name"] for m in measures if not m["description"]]
    print("missing descriptions:", missing)


if __name__ == "__main__":
    import sys
    main(sys.argv[1] if len(sys.argv) > 1 else TMDL)
