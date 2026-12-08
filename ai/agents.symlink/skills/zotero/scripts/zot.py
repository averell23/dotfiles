#!/usr/bin/env python3
"""Compact CLI for the Zotero desktop local API (read-only) + Better BibTeX.

Requires Zotero running with Settings > Advanced > "Allow other applications
on this computer to communicate with Zotero" enabled.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.parse
import urllib.request

BASE = "http://localhost:23119"
API = BASE + "/api/users/0"


def get(path, params=None, raw=False):
    url = API + path
    if params:
        url += "?" + urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            body = r.read().decode("utf-8")
            total = r.headers.get("Total-Results")
    except urllib.error.HTTPError as e:
        sys.exit(f"HTTP {e.code} for {url}")
    except urllib.error.URLError as e:
        sys.exit(f"Cannot reach Zotero at {BASE} ({e.reason}). Is Zotero running with the local API enabled?")
    return (body, total) if raw else (json.loads(body) if body else None, total)


def rpc(method, *params):
    req = urllib.request.Request(
        BASE + "/better-bibtex/json-rpc",
        data=json.dumps({"jsonrpc": "2.0", "method": method, "params": list(params)}).encode(),
        headers={"Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=60) as r:
            res = json.loads(r.read())
    except urllib.error.URLError as e:
        sys.exit(f"Better BibTeX JSON-RPC failed: {e}")
    if "error" in res:
        sys.exit(f"Better BibTeX error: {res['error']}")
    return res["result"]


def creators(d, n=3):
    cs = [c.get("lastName") or c.get("name", "") for c in d.get("creators", [])]
    return ", ".join(cs[:n]) + (" et al." if len(cs) > n else "")


def year(d):
    m = re.search(r"\d{4}", d.get("date", ""))
    return m.group(0) if m else "n.d."


def line(item):
    d = item["data"]
    t = d.get("itemType")
    if t in ("attachment", "note", "annotation"):
        label = d.get("title") or re.sub("<[^>]+>", "", d.get("note", ""))[:80]
        extra = d.get("contentType", "")
        return f"{d['key']}  [{t}] {label} {extra}".rstrip()
    ck = d.get("citationKey") or ""
    title = re.sub(r"\s+", " ", d.get("title", "")).strip()
    return f"{d['key']}  [{t}] {creators(d)} ({year(d)}) {title}" + (f"  @{ck}" if ck else "")


def print_items(items, total):
    for i in items:
        print(line(i))
    if total is not None and int(total) > len(items):
        print(f"... {len(items)} of {total} shown (use --limit / --start)")


def list_params(a, **extra):
    p = {"format": "json", "limit": a.limit, "start": a.start, "sort": a.sort, "direction": a.direction}
    p.update(extra)
    return p


def cmd_search(a):
    p = list_params(a, q=a.query, qmode="everything" if a.fulltext else "titleCreatorYear",
                    tag=a.tag, itemType=a.type)
    path = f"/collections/{a.collection}/items/top" if a.collection else "/items/top"
    print_items(*get(path, p))


def cmd_recent(a):
    a.sort, a.direction = "dateAdded", "desc"
    print_items(*get("/items/top", list_params(a)))


def cmd_get(a):
    item, _ = get(f"/items/{a.key}")
    d = item["data"]
    if a.json:
        print(json.dumps(d, indent=1, ensure_ascii=False))
        return
    skip = {"key", "version", "relations", "creators", "tags", "collections", "abstractNote"}
    print(line(item))
    print("authors: " + "; ".join(
        f"{c.get('lastName', c.get('name', ''))}, {c.get('firstName', '')} ({c['creatorType']})".replace(", ()", "")
        for c in d.get("creators", [])))
    for k, v in d.items():
        if k not in skip and v not in ("", [], {}, None):
            print(f"{k}: {v}")
    if d.get("tags"):
        print("tags: " + ", ".join(t["tag"] for t in d["tags"]))
    if d.get("collections"):
        print("collections: " + ", ".join(d["collections"]))
    if d.get("abstractNote"):
        print("abstract: " + d["abstractNote"])
    kids, _ = get(f"/items/{a.key}/children", {"format": "json"})
    if kids:
        print("children:")
        for k in kids:
            print("  " + line(k))


def cmd_children(a):
    kids, _ = get(f"/items/{a.key}/children", {"format": "json"})
    for k in kids:
        d = k["data"]
        print(line(k))
        if a.notes and d["itemType"] == "note":
            print("    " + re.sub(r"\s+", " ", re.sub("<[^>]+>", " ", d.get("note", ""))).strip())
        if d["itemType"] == "attachment":
            enc = k.get("links", {}).get("enclosure", {}).get("href")
            if enc:
                print("    file: " + urllib.parse.unquote(enc.replace("file://", "")))


def cmd_fulltext(a):
    key = a.key
    data, _ = get(f"/items/{key}")
    if data["data"]["itemType"] != "attachment":
        kids, _ = get(f"/items/{key}/children", {"format": "json"})
        atts = [k["data"] for k in kids if k["data"]["itemType"] == "attachment"]
        if not atts:
            sys.exit("No attachments on this item.")
        atts.sort(key=lambda d: d.get("contentType") != "application/pdf")  # prefer PDF
        key = atts[0]["key"]
    body, _ = get(f"/items/{key}/fulltext", raw=True)
    if not body:
        sys.exit(f"No indexed full text for attachment {key}.")
    text = json.loads(body).get("content", "")
    if a.max and len(text) > a.max:
        print(text[: a.max])
        print(f"\n... truncated at {a.max} of {len(text)} chars (use --max 0 for all)")
    else:
        print(text)


def cmd_collections(a):
    cols, _ = get("/collections", {"format": "json", "limit": 100})
    by_parent = {}
    for c in cols:
        by_parent.setdefault(c["data"].get("parentCollection") or None, []).append(c)

    def walk(parent, depth):
        for c in sorted(by_parent.get(parent, []), key=lambda c: c["data"]["name"].lower()):
            n = c.get("meta", {}).get("numItems", "?")
            print(f"{'  ' * depth}{c['key']}  {c['data']['name']} ({n})")
            walk(c["key"], depth + 1)

    walk(None, 0)


def cmd_collection(a):
    print_items(*get(f"/collections/{a.key}/items/top", list_params(a)))


def cmd_tags(a):
    tags, _ = get("/tags", {"limit": a.limit})
    print(", ".join(sorted({t["tag"] for t in tags}, key=str.lower)))


def cmd_cite(a):
    out = []
    for key in a.keys:
        item, _ = get(f"/items/{key}", {"format": "json", "include": "bib,citation", "style": a.style})
        field = "citation" if a.inline else "bib"
        out.append(re.sub(r"\s+", " ", re.sub("<[^>]+>", "", item.get(field, ""))).strip())
    import html
    print("\n".join(html.unescape(o) for o in out))


def cmd_bibtex(a):
    keys = list(a.keys)
    item_keys = [k for k in keys if re.fullmatch(r"[A-Z0-9]{8}", k)]
    if item_keys:
        mapping = rpc("item.citationkey", item_keys)
        keys = [mapping.get(k, k) for k in keys]
    print(rpc("item.export", keys, a.translator))


def cmd_attachments(a):
    ck = a.key
    if re.fullmatch(r"[A-Z0-9]{8}", ck):
        ck = rpc("item.citationkey", [ck]).get(ck, ck)
    for att in rpc("item.attachments", ck):
        print(att.get("path") or att.get("open"))


def main():
    p = argparse.ArgumentParser(description=__doc__)
    sub = p.add_subparsers(dest="cmd", required=True)

    def paging(sp, limit=25):
        sp.add_argument("--limit", type=int, default=limit)
        sp.add_argument("--start", type=int, default=0)
        sp.add_argument("--sort", default=None, help="e.g. dateAdded, dateModified, title, creator, date")
        sp.add_argument("--direction", default=None, choices=["asc", "desc"])

    s = sub.add_parser("search", help="search top-level items")
    s.add_argument("query", nargs="?", default=None)
    s.add_argument("--fulltext", action="store_true", help="also search all fields + PDF full text")
    s.add_argument("--tag")
    s.add_argument("--type", help="itemType, e.g. journalArticle, book, -attachment")
    s.add_argument("--collection", help="restrict to collection key")
    paging(s)
    s.set_defaults(f=cmd_search)

    s = sub.add_parser("recent", help="recently added items")
    paging(s, 15)
    s.set_defaults(f=cmd_recent)

    s = sub.add_parser("get", help="item metadata + children")
    s.add_argument("key")
    s.add_argument("--json", action="store_true")
    s.set_defaults(f=cmd_get)

    s = sub.add_parser("children", help="attachments/notes of an item")
    s.add_argument("key")
    s.add_argument("--notes", action="store_true", help="print note text")
    s.set_defaults(f=cmd_children)

    s = sub.add_parser("fulltext", help="indexed text of an attachment (or the first attachment of an item)")
    s.add_argument("key")
    s.add_argument("--max", type=int, default=20000, help="max chars, 0 = unlimited")
    s.set_defaults(f=cmd_fulltext)

    s = sub.add_parser("collections", help="collection tree with keys")
    s.set_defaults(f=cmd_collections)

    s = sub.add_parser("collection", help="items in a collection")
    s.add_argument("key")
    paging(s, 50)
    s.set_defaults(f=cmd_collection)

    s = sub.add_parser("tags", help="list tags")
    s.add_argument("--limit", type=int, default=500)
    s.set_defaults(f=cmd_tags)

    s = sub.add_parser("cite", help="formatted bibliography entry / inline citation (CSL)")
    s.add_argument("keys", nargs="+")
    s.add_argument("--style", default="apa", help="CSL style id, e.g. apa, chicago-author-date, ieee, modern-language-association")
    s.add_argument("--inline", action="store_true", help="in-text citation instead of bibliography entry")
    s.set_defaults(f=cmd_cite)

    s = sub.add_parser("bibtex", help="export via Better BibTeX (item keys or citation keys)")
    s.add_argument("keys", nargs="+")
    s.add_argument("--translator", default="Better BibTeX", help="e.g. 'Better BibLaTeX', 'Better CSL JSON'")
    s.set_defaults(f=cmd_bibtex)

    s = sub.add_parser("attachments", help="file paths of attachments (via Better BibTeX)")
    s.add_argument("key", help="item key or citation key")
    s.set_defaults(f=cmd_attachments)

    a = p.parse_args()
    a.f(a)


if __name__ == "__main__":
    main()
