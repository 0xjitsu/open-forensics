#!/usr/bin/env python3
"""Download the public Retraction Watch database (CSV) from Crossref's GitLab repository.

Usage: python3 scripts/get_retraction_watch.py
Saves data/retraction_watch.csv (about 70 MB). The file is not stored in this repo.
Source: https://gitlab.com/crossref/retraction-watch-data
"""
import os, sys, urllib.request

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
URL = "https://gitlab.com/crossref/retraction-watch-data/-/raw/main/retraction_watch.csv"
DEST = os.path.join(HERE, "data", "retraction_watch.csv")


def main():
    import argparse
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--json", action="store_true", help="Print machine-readable JSON.")
    args = ap.parse_args()
    sys.path.insert(0, HERE)
    import json_output
    json_output.run(args.json, download, lambda _: None)


def download():
    os.makedirs(os.path.dirname(DEST), exist_ok=True)
    tmp = DEST + ".part"
    req = urllib.request.Request(URL, headers={"User-Agent": "open-forensics"})
    with urllib.request.urlopen(req, timeout=120) as r, open(tmp, "wb") as f:
        while True:
            chunk = r.read(1 << 20)
            if not chunk:
                break
            f.write(chunk)
    with open(tmp, encoding="utf-8", errors="replace") as f:
        header = f.readline()
    if "OriginalPaperDOI" not in header:
        os.remove(tmp)
        sys.exit("Downloaded file does not look like the Retraction Watch CSV.")
    os.replace(tmp, DEST)
    print("Saved", DEST, "({:,} bytes)".format(os.path.getsize(DEST)))
    return {"files": [{"path": DEST, "bytes": os.path.getsize(DEST)}]}


if __name__ == "__main__":
    main()
