#!/usr/bin/env python3
"""Download large public datasets for open-forensics v2 (not committed to git)."""
import os, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FILES = [
    ("https://raw.githubusercontent.com/forrtproject/FReD-data/main/output/flora_filtered.csv", os.path.join(HERE, "data", "v2", "flora_filtered.csv")),
    ("https://gitlab.com/crossref/retraction-watch-data/-/raw/main/retraction_watch.csv", os.path.join(HERE, "data", "retraction_watch.csv")),
]

def main():
    import argparse
    import sys
    sys.path.insert(0, HERE)
    import json_output

    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = ap.parse_args()

    def download():
        for url, dest in FILES:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
            if os.path.exists(dest) and os.path.getsize(dest) > 100000:
                print("Already present:", dest)
                continue
            print("Downloading:", url)
            req = urllib.request.Request(url, headers={"User-Agent": "open-forensics/2.0"})
            with urllib.request.urlopen(req, timeout=120) as r, open(dest, "wb") as f:
                while True:
                    chunk = r.read(1 << 20)
                    if not chunk:
                        break
                    f.write(chunk)
            print("Saved:", dest, f"({os.path.getsize(dest):,} bytes)")
        return {"files": [{"path": dest, "bytes": os.path.getsize(dest)} for _, dest in FILES]}

    json_output.run(args.json, download, lambda _: None)


if __name__ == "__main__":
    main()
