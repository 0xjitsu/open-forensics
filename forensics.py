#!/usr/bin/env python3
"""open-forensics: one-command, free, local screening of a paper.

Usage:
  python3 forensics.py <PDF path | DOI | arXiv id | PMC id> [--out reports] [--offline]

Checks (all free):
  1. Retraction / correction lookup: local Retraction Watch CSV (Crossref) + Crossref API "updated-by"
  2. PubPeer: builds the public search link (PubPeer's lookup API needs a registered key)
  3. statcheck-style: recompute p-values from reported t, F, r, chi-square, z (APA format)
  4. GRIM: is a reported mean of integer data possible given the sample size?
  5. Tortured phrases: Problematic Paper Screener list (via torturedcheck, CC BY 4.0)

Output: a plain-language Markdown report + JSON with the evidence.
Flags are things to check, not accusations.
"""
import argparse, csv, datetime, html, json, math, os, re, subprocess, sys, urllib.parse, urllib.request
from decimal import Decimal, ROUND_HALF_UP

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(HERE, "data")
UA = {"User-Agent": "open-forensics-demo/0.1 (research integrity screening)"}


def http_get(url, timeout=40, binary=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        b = r.read()
    return b if binary else b.decode("utf-8", "replace")


def classify(s):
    if os.path.exists(s):
        return "pdf", s
    s2 = s.strip()
    m = re.match(r"(?:https?://(?:dx\.)?doi\.org/)?(10\.\d{4,9}/\S+)$", s2)
    if m:
        return "doi", m.group(1)
    if s2.upper().startswith("PMC"):
        return "pmc", "PMC" + re.sub(r"\D", "", s2)
    m = re.match(r"(?:arxiv:|https?://arxiv\.org/(?:abs|pdf)/)?(\d{4}\.\d{4,5}(?:v\d+)?|[a-z\-]+/\d{7})(?:\.pdf)?$", s2, re.I)
    if m:
        return "arxiv", m.group(1)
    raise SystemExit("Could not tell what '%s' is. Give a PDF path, a DOI, an arXiv id or a PMC id." % s)


def epmc_lookup(query):
    url = "https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + urllib.parse.urlencode(
        {"query": query, "format": "json", "pageSize": 3})
    try:
        d = json.loads(http_get(url))
        for r in d.get("resultList", {}).get("result", []):
            return r
    except Exception:
        return None
    return None


def xml_to_text(x):
    x = re.sub(r"<(xref|label)\b[^>]*>.*?</\1>", " ", x, flags=re.S)
    x = re.sub(r"<[^>]+>", " ", x)
    return html.unescape(x)


def pdf_to_text(path):
    out = subprocess.run(["pdftotext", path, "-"], capture_output=True)
    return out.stdout.decode("utf-8", "replace")


def resolve(kind, val, workdir):
    info = {"doi": None, "title": None, "source": None, "notes": [], "text": ""}
    if kind == "pdf":
        info["text"] = pdf_to_text(val)
        info["source"] = val
        m = re.search(r"\b10\.\d{4,9}/[^\s\"<>]+", info["text"][:8000])
        if m:
            info["doi"] = m.group(0).rstrip(".,;)")
        return info
    if kind == "arxiv":
        pdf = os.path.join(workdir, "arxiv_" + val.replace("/", "_") + ".pdf")
        open(pdf, "wb").write(http_get("https://arxiv.org/pdf/" + val, binary=True))
        info["text"] = pdf_to_text(pdf)
        info["source"] = "https://arxiv.org/abs/" + val
        try:
            meta = http_get("http://export.arxiv.org/api/query?id_list=" + val)
            ts = re.findall(r"<title>(.*?)</title>", meta, re.S)
            if len(ts) > 1:
                info["title"] = " ".join(ts[1].split())
            m = re.search(r"<arxiv:doi[^>]*>(.*?)</arxiv:doi>", meta)
            if m:
                info["doi"] = m.group(1).strip()
        except Exception as e:
            info["notes"].append("arXiv metadata not fetched: %s" % e)
        return info
    rec = epmc_lookup('DOI:"%s"' % val if kind == "doi" else "PMCID:%s" % val)
    if kind == "doi":
        info["doi"] = val
    if rec:
        info["title"] = rec.get("title")
        info["doi"] = info["doi"] or rec.get("doi")
        pmcid = rec.get("pmcid")
        if pmcid:
            try:
                x = http_get("https://www.ebi.ac.uk/europepmc/webservices/rest/%s/fullTextXML" % pmcid)
                if "<article" in x:
                    info["text"] = xml_to_text(x)
                    info["source"] = "Europe PMC full text " + pmcid
            except Exception:
                pass
    if not info["text"] and info["doi"]:
        try:
            oa = json.loads(http_get("https://api.openalex.org/works/doi:" + info["doi"]))
            info["title"] = info["title"] or oa.get("title")
            pdf_url = (oa.get("best_oa_location") or {}).get("pdf_url")
            if pdf_url:
                pdf = os.path.join(workdir, "oa_" + re.sub(r"\W", "_", info["doi"]) + ".pdf")
                open(pdf, "wb").write(http_get(pdf_url, binary=True))
                if open(pdf, "rb").read(4) == b"%PDF":
                    info["text"] = pdf_to_text(pdf)
                    info["source"] = pdf_url
        except Exception as e:
            info["notes"].append("Open-access PDF lookup failed: %s" % e)
    if not info["text"]:
        info["notes"].append("Full text not available for free; only the record lookups (retraction, PubPeer link) ran.")
    return info


def norm_doi(d):
    return (d or "").strip().lower().replace("https://doi.org/", "").replace("http://doi.org/", "")


def retraction_check(doi, offline=False):
    res = {"doi": doi, "rw_records": [], "crossref_updates": [], "status": "unknown", "notes": []}
    if not doi:
        res["notes"].append("No DOI found, so the retraction lookup was skipped.")
        return res
    path = os.path.join(DATA, "retraction_watch.csv")
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            for r in csv.DictReader(f):
                if norm_doi(r.get("OriginalPaperDOI")) == norm_doi(doi):
                    res["rw_records"].append({k: r.get(k) for k in
                        ["Record ID", "RetractionNature", "RetractionDate", "RetractionDOI", "Reason", "Journal"]})
        res["rw_snapshot"] = datetime.datetime.fromtimestamp(os.path.getmtime(path)).strftime("%Y-%m-%d")
    else:
        res["notes"].append("Local Retraction Watch CSV missing.")
    if not offline:
        try:
            m = json.loads(http_get("https://api.crossref.org/works/" + urllib.parse.quote(doi)))["message"]
            res["title"] = (m.get("title") or [None])[0]
            for u in m.get("updated-by", []) or []:
                dp = u.get("updated", {}).get("date-parts", [[""]])[0]
                res["crossref_updates"].append({"type": u.get("type"), "label": u.get("label"),
                                                "doi": u.get("DOI"), "source": u.get("source"),
                                                "date": "-".join(str(p) for p in dp)})
        except Exception as e:
            res["notes"].append("Crossref lookup failed (%s); used the local Retraction Watch copy only." % e)
    natures = [(r["RetractionNature"] or "").lower() for r in res["rw_records"]] + \
              [(u.get("type") or "").lower() for u in res["crossref_updates"]]
    if any(n == "retraction" for n in natures):
        res["status"] = "RETRACTED"
    elif any("concern" in n for n in natures):
        res["status"] = "EXPRESSION OF CONCERN"
    elif natures:
        res["status"] = "HAS NOTICE (" + ", ".join(sorted(set(natures))) + ")"
    else:
        res["status"] = "no retraction or notice found"
    return res


NUM = r"[-\u2212\u2013]?\s*\d*\.?\d+"
STAT_RE = re.compile(
    r"(?<![A-Za-z\u0370-\u03ff])(?P<stat>\u03c7\s*2|\u03c7\s*\u00b2|\u03a7\s*2|t|F|r|Z|z)\s*\(\s*(?P<df1>\d+(?:\.\d+)?)\s*(?:,\s*(?P<df2>\d+(?:\.\d+)?)\s*)?\)"
    r"\s*(?P<cmp>[=<>])\s*(?P<val>" + NUM + r")"
    r"\s*[,;]?\s*p\s*(?P<pcmp>[<=>])\s*(?P<p>(?:\d?\.\d+|\d+))", re.UNICODE)


def to_float(s):
    return float(s.replace("\u2212", "-").replace("\u2013", "-").replace(" ", ""))


def decimals(s):
    s = s.strip()
    if s.startswith("."):
        return len(s) - 1
    return len(s.split(".")[1]) if "." in s else 0


def computed_p(stat, val, df1, df2):
    from scipy import stats
    s = stat.replace(" ", "")
    if s == "t":
        return 2 * stats.t.sf(abs(val), df1)
    if s == "F":
        if df2 is None:
            return None
        return stats.f.sf(val, df1, df2)
    if s.startswith("\u03c7") or s.startswith("\u03a7"):
        return stats.chi2.sf(val, df1)
    if s in ("Z", "z"):
        return 2 * stats.norm.sf(abs(val))
    if s == "r":
        if abs(val) >= 1:
            return None
        t = val * math.sqrt(df1 / (1 - val * val))
        return 2 * stats.t.sf(abs(t), df1)
    return None


def as_p(pstr):
    return float(pstr if not pstr.startswith(".") else "0" + pstr)


def p_matches(reported_cmp, reported_str, cp):
    d = decimals(reported_str)
    rp = as_p(reported_str)
    q = Decimal(1).scaleb(-d)
    rounded = float(Decimal(repr(float(cp))).quantize(q, rounding=ROUND_HALF_UP))
    tol = 10 ** (-(d + 3))
    half = 0.5 * 10 ** (-d)
    if reported_cmp == "=":
        return abs(rounded - rp) < tol
    if reported_cmp == "<":
        return cp < rp + half
    if reported_cmp == ">":
        return cp > rp - half
    return False


def statcheck(text):
    flat = " ".join(text.split())
    mentions_adjustment = bool(re.search(r"bonferroni|holm|tukey|sidak|FDR|false discovery|multiple[- ]comparisons?|adjusted p|corrected p|p[- ]values? (?:were |was )?(?:adjusted|corrected)|(?:adjusted|corrected) (?:for|with) (?:the )?multiple", flat, re.I))
    rows = []
    for m in STAT_RE.finditer(flat):
        stat = m.group("stat")
        df1 = float(m.group("df1"))
        df2 = float(m.group("df2")) if m.group("df2") else None
        if m.group("cmp") != "=":
            continue
        try:
            val = to_float(m.group("val"))
        except ValueError:
            continue
        cp = computed_p(stat, val, df1, df2)
        if cp is None:
            continue
        st = stat.strip()
        two = st in ("t", "r", "Z", "z")
        pcmp, pstr = m.group("pcmp"), m.group("p")
        ok2 = p_matches(pcmp, pstr, cp)
        ok1 = two and p_matches(pcmp, pstr, cp / 2)
        rp = as_p(pstr)
        if pcmp == "=":
            sr = rp < 0.05
        elif pcmp == "<":
            sr = rp <= 0.05
        else:
            sr = False if rp >= 0.05 else None
        decision_error = (sr is not None) and (not ok2) and (not ok1) and ((cp < 0.05) != sr) and (((cp / 2) < 0.05) != sr)
        d = decimals(pstr)
        rp_val = as_p(pstr)
        mult = None
        if ok2:
            verdict = "consistent"
        elif ok1:
            verdict = "consistent if one-tailed"
        elif pcmp == "=" and abs(cp - rp_val) <= 0.5 * 10 ** (-d) + 1e-9:
            verdict = "consistent (within rounding)"
        else:
            for k in (range(2, 7) if mentions_adjustment else []):
                if pcmp != "=":
                    break
                target = min(1.0, k * cp)
                if p_matches("=", pstr, target) or abs(target - rp_val) <= max(0.5 * 10 ** (-d), 0.06 * rp_val) + 1e-9:
                    mult = k
                    break
            if mult:
                verdict = "reported p is about %dx the recomputed p (likely adjusted for multiple comparisons)" % mult
            elif pcmp == "=" and abs(cp - rp_val) <= 0.006 and ((cp < 0.05) == (rp_val < 0.05)):
                verdict = "small difference, same conclusion (likely rounding of the statistic)"
            elif decision_error:
                verdict = "DECISION ERROR"
            else:
                verdict = "inconsistent"
        rows.append({"reported": m.group(0), "test": st, "statistic": val, "df1": df1, "df2": df2,
                     "reported_p": pcmp + " " + pstr, "computed_p": round(float(cp), 6),
                     "computed_p_one_tailed": round(float(cp) / 2, 6) if two else None,
                     "verdict": verdict, "multiplier": mult, "context": flat[max(0, m.start() - 90): m.end() + 30]})
    return rows


MEAN_RE = re.compile(r"(?<![A-Za-z])(?:M|Mean|mean)(?:\s+(?:age|score|value))?\s*=\s*(?P<mean>\d+\.\d+)")
N_RE = re.compile(r"(?<![A-Za-z])(?P<lab>[Nn])\s*=\s*(?P<n>\d[\d,]*)")


def grim_possible(mean_str, n, items=1):
    d = len(mean_str.split(".")[1])
    m = float(mean_str)
    half = 0.5 * 10 ** (-d) + 1e-9
    units = n * items
    lo = math.ceil((m - half) * units - 1e-9)
    hi = math.floor((m + half) * units + 1e-9)
    for k in range(max(lo, 0), hi + 1):
        r = Decimal(k) / Decimal(units)
        if float(r.quantize(Decimal(1).scaleb(-d), rounding=ROUND_HALF_UP)) == m:
            return True
    return False


def grim(text, window=160):
    flat = " ".join(text.split())
    rows = []
    all_n = [int(x.group("n").replace(",", "")) for x in N_RE.finditer(flat)]
    overall = None
    if all_n:
        from collections import Counter
        overall = Counter(all_n).most_common(1)[0][0]
    for m in MEAN_RE.finditer(flat):
        mean_str = m.group("mean")
        seg_after = flat[m.end(): m.end() + window]
        seg_before = flat[max(0, m.start() - window): m.start()]
        cands = []
        for n in N_RE.finditer(seg_after):
            cands.append((n.start(), int(n.group("n").replace(",", "")), n.group(0)))
        for n in N_RE.finditer(seg_before):
            cands.append((len(seg_before) - n.end() + 1, int(n.group("n").replace(",", "")), n.group(0)))
        n_source = "nearest N in text"
        if not cands:
            if overall is None:
                continue
            cands = [(0, overall, "N = %s" % format(overall, ","))]
            n_source = "most common N in the paper (no N next to this mean)"
        cands.sort()
        _, n, ntxt = cands[0]
        if n < 2 or n > 100000:
            continue
        is_age = bool(re.search(r"age", flat[max(0, m.start() - 25): m.start()], re.I))
        ok1 = grim_possible(mean_str, n, 1)
        rows.append({"mean": mean_str, "n": n, "n_text": ntxt, "possible_integer_items": ok1,
                     "looks_like_age": is_age, "n_source": n_source,
                     "context": flat[max(0, m.start() - 80): m.end() + 80],
                     "verdict": "possible" if ok1 else "GRIM-inconsistent if the data are whole numbers"})
    return rows


def tortured(text):
    path = os.path.join(DATA, "tortured-phrases.json")
    if not os.path.exists(path):
        return None
    d = json.load(open(path))
    flat = " ".join(text.split()).lower()
    hits = []
    for p in d["phrases"]:
        tp = p["tortured"].lower().strip()
        if len(tp) < 6 or " " not in tp:
            continue
        for m in re.finditer(r"\b" + re.escape(tp) + r"\b", flat):
            hits.append({"tortured": p["tortured"], "expected": p.get("correct"),
                         "context": flat[max(0, m.start() - 80): m.end() + 80]})
    return {"list_version": d.get("version"), "list_updated": d.get("lastUpdated"),
            "phrases_in_list": len(d["phrases"]), "hits": hits}


def md_escape(s):
    return (s or "").replace("|", "\\|").replace("\n", " ")


def build_report(inp, kind, info, retr, stats_rows, grim_rows, tort):
    L = []
    title = info.get("title") or retr.get("title") or os.path.basename(str(inp))
    L.append("# Open forensics report: %s" % title)
    L.append("")
    L.append("> **Flags to check, not accusations.** Everything below is an automatic screen. A flag can come from a typo, rounding, a one-tailed test, or text-extraction glitches. Only a person reading the paper (and ideally the data) can decide what a flag means.")
    L.append("")
    L.append("- Input: %s (%s)" % (inp, kind))
    L.append("- DOI: %s" % (info.get("doi") or "not found"))
    L.append("- Text source: %s" % (info.get("source") or "none"))
    L.append("- Words of text read: {:,}".format(len(info.get("text", "").split())))
    L.append("- Run: %s" % datetime.datetime.now().strftime("%Y-%m-%d %H:%M"))
    for n in info.get("notes", []):
        L.append("- Note: %s" % n)
    L.append("")

    bad_stats = [r for r in stats_rows if r["verdict"] in ("inconsistent", "DECISION ERROR")]
    small = [r for r in stats_rows if r["verdict"].startswith("small difference")]
    adjusted = [r for r in stats_rows if r.get("multiplier")]
    onetail = [r for r in stats_rows if r["verdict"] == "consistent if one-tailed"]
    grim_bad = [r for r in grim_rows if not r["possible_integer_items"]]
    tort_hits = (tort or {}).get("hits", [])
    doi = info.get("doi")

    L.append("## At a glance")
    L.append("")
    L.append("| Check | Result |")
    L.append("|---|---|")
    L.append("| Retraction / notices | **%s** |" % retr["status"])
    L.append("| Statistics recomputed (statcheck-style) | %d checked: %d consistent, %d small rounding differences, %d likely adjusted for multiple comparisons, %d inconsistent |" % (len(stats_rows), len([r for r in stats_rows if r["verdict"].startswith("consistent")]), len(small), len(adjusted), len(bad_stats)))
    L.append("| GRIM on reported means | %d mean/N pairs checked, %d flagged |" % (len(grim_rows), len(grim_bad)))
    L.append("| Tortured phrases | %d found |" % len(tort_hits) if tort is not None else "| Tortured phrases | list missing |")
    if doi:
        L.append("| PubPeer | [open PubPeer search](https://pubpeer.com/search?q=%s) |" % urllib.parse.quote(doi))
    else:
        L.append("| PubPeer | no DOI |")
    L.append("")

    L.append("## 1. Retraction and notice lookup")
    L.append("")
    L.append("Status: **%s**" % retr["status"])
    L.append("")
    if retr["rw_records"]:
        L.append("| Source | Type | Date | Notice DOI | Reasons |")
        L.append("|---|---|---|---|---|")
        for r in retr["rw_records"]:
            L.append("| Retraction Watch (local copy, %s) | %s | %s | %s | %s |" % (
                retr.get("rw_snapshot", ""), r["RetractionNature"], r["RetractionDate"], r["RetractionDOI"], md_escape(r["Reason"])))
        L.append("")
    for u in retr["crossref_updates"]:
        L.append("- Crossref (%s): %s on %s, notice DOI [%s](https://doi.org/%s)" % (u["source"], u["label"] or u["type"], u["date"], u["doi"], u["doi"]))
    if not retr["rw_records"] and not retr["crossref_updates"]:
        L.append("No retraction, expression of concern or correction was found in the Retraction Watch database or Crossref. Absence of a notice does not mean the paper is sound.")
    for n in retr["notes"]:
        L.append("- Note: %s" % n)
    L.append("")

    L.append("## 2. Statistics consistency (statcheck-style)")
    L.append("")
    L.append("For each result written in APA style, like t(28) = 2.20, p = .03, the p-value is recomputed from the test statistic and degrees of freedom and compared with the reported p, allowing for rounding.")
    L.append("")
    if stats_rows:
        L.append("| # | Reported | Recomputed p (two-tailed) | Verdict |")
        L.append("|---|---|---|---|")
        for i, r in enumerate(stats_rows, 1):
            L.append("| %d | %s | %s | %s |" % (i, md_escape(r["reported"]), r["computed_p"], r["verdict"]))
        L.append("")
        flagged = bad_stats + onetail
        if flagged:
            L.append("Context for flagged results:")
            L.append("")
            for r in flagged:
                L.append("- %s -> %s. ...%s..." % (md_escape(r["reported"]), r["verdict"], md_escape(r["context"])))
            L.append("")
    else:
        L.append("No results in APA style (t(df) = ..., p = ...) were found in the text. Many papers report statistics only in tables or figures, which this check does not read.")
        L.append("")
    L.append("Limits: only APA-style text is read; one-tailed tests, corrected degrees of freedom and rounding can cause false flags; a consistent p-value says nothing about whether the underlying data are right.")
    L.append("")

    L.append("## 3. GRIM test on reported means")
    L.append("")
    L.append("If data are whole numbers (like 1-5 Likert answers), a mean with a given sample size can only take certain values. GRIM checks whether the reported mean is one of them.")
    L.append("")
    if grim_rows:
        L.append("| Reported mean | Sample size used | Where N came from | Verdict | Context |")
        L.append("|---|---|---|---|---|")
        for r in grim_rows:
            v = r["verdict"] + (" (age: often whole years, but not always)" if r["looks_like_age"] else "")
            L.append("| %s | %s | %s | %s | ...%s... |" % (r["mean"], r["n_text"], r.get("n_source", ""), v, md_escape(r["context"])))
    else:
        L.append("No reported mean with a nearby sample size was found.")
    L.append("")
    L.append("Limits: the sample size is guessed from the nearest N = in the text and can be wrong; means of averaged multi-item scales or continuous measures (time, weight) are not covered by plain GRIM.")
    L.append("")

    L.append("## 4. Tortured phrases")
    L.append("")
    if tort is None:
        L.append("Phrase list missing.")
    else:
        L.append("Checked against {:,} known tortured phrases from the Problematic Paper Screener (list v{}, updated {}). Tortured phrases are odd paraphrases, like 'profound neural organization' for 'deep neural network', often a sign of disguised copied text.".format(
            tort["phrases_in_list"], tort["list_version"], tort["list_updated"]))
        L.append("")
        if tort_hits:
            for h in tort_hits:
                L.append("- **%s** (probably means '%s'): ...%s..." % (h["tortured"], h["expected"], md_escape(h["context"])))
        else:
            L.append("No tortured phrases found.")
    L.append("")

    L.append("## 5. PubPeer")
    L.append("")
    if doi:
        L.append("PubPeer's lookup API needs a registered developer key, so comments were not counted automatically. Check by hand: [PubPeer search for %s](https://pubpeer.com/search?q=%s)." % (doi, urllib.parse.quote(doi)))
    else:
        L.append("No DOI, so no PubPeer link.")
    L.append("")
    L.append("## What this tool does not check")
    L.append("")
    L.append("- Image duplication or manipulation in figures.")
    L.append("- Whether the raw data exist or contain duplicated rows (that needs the data files).")
    L.append("- Tables and figures, and statistics not written in APA style.")
    L.append("- p-curve / z-curve, which need many results across a set of papers, not one paper.")
    L.append("")
    L.append("Data sources: Retraction Watch database via Crossref (public CSV), Crossref REST API, Europe PMC, Problematic Paper Screener tortured-phrase list (CC BY 4.0, via giladfeldman/torturedcheck).")
    return "\n".join(L) + "\n"


def slug(s):
    return re.sub(r"[^A-Za-z0-9._-]+", "_", s)[:80].strip("_")


def main():
    ap = argparse.ArgumentParser(description="Free, local research-integrity screening of one paper.")
    ap.add_argument("input", help="PDF path, DOI, arXiv id or PMC id")
    ap.add_argument("--out", default=os.path.join(HERE, "reports"))
    ap.add_argument("--offline", action="store_true", help="skip online lookups (Crossref)")
    ap.add_argument("--json", action="store_true", help="print the report as JSON")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    work = os.path.join(HERE, "papers", "fetched")
    os.makedirs(work, exist_ok=True)
    kind, val = classify(a.input)
    info = resolve(kind, val, work)
    retr = retraction_check(info.get("doi"), offline=a.offline)
    if not info.get("title") and retr.get("title"):
        info["title"] = retr["title"]
    text = info.get("text", "")
    stats_rows = statcheck(text) if text else []
    grim_rows = grim(text) if text else []
    tort = tortured(text) if text else None
    name = slug(info.get("doi") or os.path.basename(val))
    md = build_report(a.input, kind, info, retr, stats_rows, grim_rows, tort)
    md_path = os.path.join(a.out, name + ".md")
    open(md_path, "w").write(md)
    result = {"input": a.input, "kind": kind, "info": {k: v for k, v in info.items() if k != "text"},
              "retraction": retr, "statcheck": stats_rows, "grim": grim_rows, "tortured": tort}
    json_path = os.path.join(a.out, name + ".json")
    with open(json_path, "w") as fh:
        json.dump(result, fh, indent=2, ensure_ascii=False)
    if a.json:
        return {**result, "markdown_path": md_path, "json_path": json_path}
    print(md_path)


def cli():
    if "--json" in sys.argv[1:]:
        import json_output
        json_output.run(True, main, None)
    else:
        main()


if __name__ == "__main__":
    cli()
