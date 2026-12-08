#!/usr/bin/env python3
"""Build a Zotero import folder (RIS file + attached files).

Stdlib only. Subcommands:
  doi DOI [DOI ...]            fetch metadata from doi.org, print spec items (JSON)
  clip FILE.md [...] [--attach] spec items from Obsidian Web Clipper notes
  download URL DEST            download a file; for .pdf, verify it really is a PDF
  build SPEC.json --out DIR    write DIR/import.ris and copy files into DIR/files/

Spec format: a JSON list of items, see SKILL.md.
"""
import argparse
import json
import os
import re
import shutil
import sys
import urllib.error
import urllib.request

UA = "zotero-import-skill/1.0 (python urllib)"

# Zotero item type -> RIS TY code (codes Zotero's RIS translator maps back)
TYPES = {
    "journalArticle": "JOUR", "book": "BOOK", "bookSection": "CHAP",
    "conferencePaper": "CPAPER", "report": "RPRT", "thesis": "THES",
    "webpage": "ELEC", "blogPost": "BLOG", "newspaperArticle": "NEWS",
    "magazineArticle": "MGZN", "statute": "STAT", "case": "CASE",
    "preprint": "JOUR", "document": "GEN", "manuscript": "UNPB",
    "dataset": "DATA", "videoRecording": "VIDEO", "podcast": "SOUND",
}

CSL_TYPES = {
    "article-journal": "journalArticle", "journal-article": "journalArticle",
    "book": "book", "chapter": "bookSection", "book-chapter": "bookSection",
    "paper-conference": "conferencePaper", "proceedings-article": "conferencePaper",
    "report": "report", "thesis": "thesis", "dissertation": "thesis",
    "webpage": "webpage", "post-weblog": "blogPost",
    "article-newspaper": "newspaperArticle", "article-magazine": "magazineArticle",
    "posted-content": "preprint", "dataset": "dataset", "legislation": "statute",
    "legal_case": "case",
}


def die(msg):
    print(f"error: {msg}", file=sys.stderr)
    sys.exit(1)


def http_get(url, accept=None):
    headers = {"User-Agent": UA}
    if accept:
        headers["Accept"] = accept
    req = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read(), r.headers.get("Content-Type", ""), r.geturl()


# ---------------------------------------------------------------- doi

def csl_date(d):
    parts = (d or {}).get("date-parts") or [[]]
    p = [x for x in parts[0] if x]
    return "-".join(f"{int(x):02d}" if i else str(x) for i, x in enumerate(p)) or None


def csl_to_item(c):
    item = {"type": CSL_TYPES.get(c.get("type"), "journalArticle")}
    item["title"] = c.get("title") if isinstance(c.get("title"), str) else (c.get("title") or [None])[0]
    authors = []
    for a in c.get("author", []):
        if a.get("family"):
            authors.append({"family": a["family"], "given": a.get("given", "")})
        elif a.get("literal"):
            authors.append({"literal": a["literal"]})
    if authors:
        item["authors"] = authors
    eds = [{"family": a["family"], "given": a.get("given", "")} for a in c.get("editor", []) if a.get("family")]
    if eds:
        item["editors"] = eds
    date = csl_date(c.get("issued")) or csl_date(c.get("published-print")) or csl_date(c.get("published-online"))
    if date:
        item["date"] = date
    ct = c.get("container-title")
    if isinstance(ct, list):
        ct = ct[0] if ct else None
    if ct:
        item["container"] = ct
    for src, dst in [("volume", "volume"), ("issue", "issue"), ("page", "pages"),
                     ("DOI", "doi"), ("URL", "url"), ("publisher", "publisher"),
                     ("publisher-place", "place"), ("language", "language")]:
        if c.get(src):
            item[dst] = str(c[src])
    issn = c.get("ISSN") or c.get("ISBN")
    if issn:
        item["issn_isbn"] = issn[0] if isinstance(issn, list) else issn
    if c.get("abstract"):
        item["abstract"] = re.sub(r"<[^>]+>", "", c["abstract"]).strip()
    return item


def cmd_doi(args):
    items = []
    for doi in args.dois:
        doi = re.sub(r"^(https?://(dx\.)?doi\.org/|doi:)", "", doi.strip(), flags=re.I)
        try:
            body, _, _ = http_get(f"https://doi.org/{doi}", "application/vnd.citationstyles.csl+json")
            items.append(csl_to_item(json.loads(body)))
        except (urllib.error.URLError, json.JSONDecodeError) as e:
            print(f"warning: {doi}: {e}", file=sys.stderr)
    print(json.dumps(items, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------- clip

def parse_frontmatter(text):
    """Minimal YAML frontmatter parser: scalars, inline [a, b] lists, '- x' lists."""
    m = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not m:
        return {}
    data, key = {}, None
    for line in m.group(1).splitlines():
        if re.match(r"^\s+-\s+", line) and key:
            v = unquote(re.sub(r"^\s+-\s+", "", line))
            if not isinstance(data.get(key), list):
                data[key] = []
            data[key].append(v)
            continue
        km = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if not km:
            continue
        key, val = km.group(1), km.group(2).strip()
        if val.startswith("[") and val.endswith("]"):
            data[key] = [unquote(x.strip()) for x in val[1:-1].split(",") if x.strip()]
        else:
            data[key] = unquote(val) if val else None
    return data


def unquote(v):
    v = v.strip()
    if len(v) >= 2 and v[0] == v[-1] and v[0] in "\"'":
        v = v[1:-1]
    return re.sub(r"^\[\[(?:[^|\]]*\|)?([^\]]*)\]\]$", r"\1", v)  # [[Name]] -> Name


def split_authors(a):
    if not a:
        return []
    if isinstance(a, list):
        return [unquote(x) for x in a if x]
    # "Allen E, Singh K" (Vancouver style) or "A; B"
    sep = ";" if ";" in a else ","
    parts = [p.strip() for p in a.split(sep) if p.strip()]
    if sep == "," and not all(re.match(r"^[\w'’ -]+ [A-Z]{1,3}$", p) for p in parts):
        return [a.strip()]  # probably one "Last, First" or an organisation
    return parts


def author_obj(s):
    m = re.match(r"^([\w'’ -]+?) ([A-Z]{1,3})$", s)  # Vancouver: "Allen E"
    if m:
        return {"family": m.group(1), "given": m.group(2)}
    if s.count(",") == 1 and not re.search(r"[()\[\]]", s):  # "Last, First"
        fam, giv = s.split(",", 1)
        return {"family": fam.strip(), "given": giv.strip()}
    return {"literal": s}


def cmd_clip(args):
    items = []
    for path in args.files:
        with open(path, encoding="utf-8") as f:
            fm = parse_frontmatter(f.read())
        item = {"type": "journalArticle" if fm.get("doi") else "webpage",
                "title": fm.get("title") or os.path.splitext(os.path.basename(path))[0]}
        authors = [author_obj(a) for a in split_authors(fm.get("author"))]
        if authors:
            item["authors"] = authors
        if fm.get("published"):
            item["date"] = str(fm["published"])[:10]
        if fm.get("source"):
            item["url"] = fm["source"]
        if fm.get("doi"):
            item["doi"] = fm["doi"]
        if fm.get("created"):
            item["accessed"] = str(fm["created"])[:10]
        if fm.get("description"):
            item["abstract"] = fm["description"]
        if args.attach:
            item["files"] = [{"path": os.path.abspath(path), "title": "Clipping"}]
        item["_source"] = os.path.abspath(path)
        items.append(item)
    print(json.dumps(items, indent=2, ensure_ascii=False))


# ---------------------------------------------------------------- download

def cmd_download(args):
    try:
        body, ctype, final = http_get(args.url, "application/pdf,*/*;q=0.8")
    except urllib.error.HTTPError as e:
        die(f"HTTP {e.code} for {args.url}")
    except urllib.error.URLError as e:
        die(f"{e.reason} for {args.url}")
    if args.dest.lower().endswith(".pdf") and not body.startswith(b"%PDF"):
        die(f"not a PDF (Content-Type {ctype!r}, final URL {final}); probably a landing or paywall page. Nothing written.")
    os.makedirs(os.path.dirname(os.path.abspath(args.dest)), exist_ok=True)
    with open(args.dest, "wb") as f:
        f.write(body)
    print(f"ok {len(body)} bytes -> {args.dest}")


# ---------------------------------------------------------------- build

def ris_line(tag, value):
    value = re.sub(r"\s*\n\s*", " ", str(value)).strip()
    return f"{tag}  - {value}" if value else None


def name_str(a):
    if isinstance(a, str):
        return a
    if a.get("literal"):
        return a["literal"]
    return f"{a['family']}, {a.get('given', '')}".rstrip(", ")


def ris_date(d):
    p = str(d).split("-")
    return "/".join(p + [""] * (3 - len(p))) + "/"


def safe_name(s, maxlen=80):
    s = re.sub(r"[^\w.-]+", "_", s, flags=re.UNICODE).strip("_")
    return s[:maxlen] or "file"


def cmd_build(args):
    with open(args.spec, encoding="utf-8") as f:
        items = json.load(f)
    if not isinstance(items, list):
        die("spec must be a JSON list of items")
    out = os.path.abspath(args.out)
    files_dir = os.path.join(out, "files")
    os.makedirs(files_dir, exist_ok=True)
    spec_dir = os.path.dirname(os.path.abspath(args.spec))
    lines, problems, n_files = [], [], 0

    for i, it in enumerate(items, 1):
        typ = it.get("type", "journalArticle")
        if typ not in TYPES:
            problems.append(f"item {i}: unknown type {typ!r}, using 'document'")
            typ = "document"
        if not it.get("title"):
            problems.append(f"item {i}: no title")
        rec = [f"TY  - {TYPES[typ]}"]
        add = lambda t, v: rec.append(ris_line(t, v)) if v else None
        add("TI", it.get("title"))
        for a in it.get("authors", []):
            add("AU", name_str(a))
        for a in it.get("editors", []):
            add("A2" if typ == "bookSection" else "ED", name_str(a))
        if it.get("date"):
            add("PY", str(it["date"])[:4])
            add("DA", ris_date(it["date"]))
        cont = it.get("container")
        if cont:
            add("T2", cont)
            if typ in ("journalArticle", "preprint"):
                add("JO", cont)
        add("VL", it.get("volume"))
        add("IS", it.get("issue"))
        pages = str(it.get("pages") or "")
        if pages:
            sp, _, ep = pages.replace("–", "-").partition("-")
            add("SP", sp)
            add("EP", ep)
        add("DO", it.get("doi"))
        add("UR", it.get("url"))
        add("Y2", it.get("accessed"))
        add("PB", it.get("publisher"))
        add("CY", it.get("place"))
        add("SN", it.get("issn_isbn"))
        add("LA", it.get("language"))
        add("AB", it.get("abstract"))
        add("M3", "Preprint" if typ == "preprint" else None)
        for t in it.get("tags", []):
            add("KW", t)
        for n in it.get("notes", []):
            add("N1", n)
        for fspec in it.get("files", []):
            fpath = fspec if isinstance(fspec, str) else fspec["path"]
            src = fpath if os.path.isabs(fpath) else os.path.join(spec_dir, fpath)
            if not os.path.isfile(src):
                problems.append(f"item {i}: file missing: {fpath}")
                continue
            if src.lower().endswith(".pdf"):
                with open(src, "rb") as fh:
                    if not fh.read(5).startswith(b"%PDF"):
                        problems.append(f"item {i}: not a real PDF, skipped: {fpath}")
                        continue
            base, ext = os.path.splitext(os.path.basename(src))
            dest_name = f"{i:03d}_{safe_name(base)}{ext}"
            dest = os.path.join(files_dir, dest_name)
            if os.path.abspath(src) != os.path.abspath(dest):
                shutil.copy2(src, dest)
            add("L1", f"files/{dest_name}")
            n_files += 1
        rec.append("ER  - ")
        lines.extend([l for l in rec if l] + [""])

    ris = os.path.join(out, "import.ris")
    with open(ris, "w", encoding="utf-8", newline="\r\n") as f:
        f.write("\n".join(lines))
    print(f"wrote {ris}: {len(items)} items, {n_files} files")
    for p in problems:
        print(f"warning: {p}")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("doi"); p.add_argument("dois", nargs="+"); p.set_defaults(fn=cmd_doi)
    p = sub.add_parser("clip"); p.add_argument("files", nargs="+")
    p.add_argument("--attach", action="store_true", help="attach the clipping .md file itself")
    p.set_defaults(fn=cmd_clip)
    p = sub.add_parser("download"); p.add_argument("url"); p.add_argument("dest"); p.set_defaults(fn=cmd_download)
    p = sub.add_parser("build"); p.add_argument("spec"); p.add_argument("--out", required=True)
    p.set_defaults(fn=cmd_build)
    args = ap.parse_args()
    args.fn(args)


if __name__ == "__main__":
    main()
