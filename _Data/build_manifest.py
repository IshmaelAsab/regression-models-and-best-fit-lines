"""Regenerate _Data/raw/_manifest.csv offline (no database connection): rows, columns, bytes, SHA-256."""
import csv, hashlib, os, datetime
RAW = os.path.join(os.path.dirname(os.path.abspath(__file__)), "raw")
rows_out = []
for f in sorted(os.listdir(RAW)):
    if not f.endswith(".tsv"):
        continue
    p = os.path.join(RAW, f); h = hashlib.sha256(); n = 0
    with open(p, "rb") as fh:
        header = fh.readline(); h.update(header)
        for chunk in iter(lambda: fh.read(1 << 22), b""):
            h.update(chunk); n += chunk.count(b"\n")
    rows_out.append({"table": f[:-4], "file": f, "rows": n, "columns": header.decode("utf-8-sig").rstrip("\r\n").count("\t") + 1,
                     "bytes": os.path.getsize(p), "sha256": h.hexdigest().upper(),
                     "manifest_utc": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S")})
with open(os.path.join(RAW, "_manifest.csv"), "w", newline="", encoding="utf-8") as fh:
    w = csv.DictWriter(fh, fieldnames=list(rows_out[0]), quoting=csv.QUOTE_ALL); w.writeheader(); w.writerows(rows_out)
for r in rows_out: print(r["table"], r["rows"], r["columns"], r["bytes"])
