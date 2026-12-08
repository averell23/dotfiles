---
name: zotero-research
description: Search and read the user's local Zotero library (items, collections, tags, notes, PDF full text) and produce citations or BibTeX. Use when the user mentions Zotero, their library, references, papers they've saved, citations, or bibliographies.
---

# Zotero (local library, read-only)

Talks to the running Zotero desktop app via its local API (`http://localhost:23119/api/users/0/...`) and the Better BibTeX plugin. Zotero must be running.

Use the helper; it prints compact one-line results instead of the very verbose raw API JSON:

```sh
Z="python3 -I ~/.pi/agent/skills/zotero/scripts/zot.py"
$Z search "open office"                # title/creator/year search (top-level items)
$Z search "intelligence explosion" --fulltext   # also all fields + indexed PDF text
$Z search --tag Accidents --type journalArticle --collection H3DLWIEJ
$Z recent --limit 10                   # newest additions
$Z collections                         # collection tree with keys and item counts
$Z collection H3DLWIEJ                 # items in a collection
$Z tags
$Z get 2XEZCM8E                        # full metadata, abstract, children
$Z children 2XEZCM8E --notes           # attachments (with file paths) + note text
$Z fulltext 2XEZCM8E --max 40000       # indexed PDF text (item or attachment key)
$Z cite 2XEZCM8E 5GST99NX --style apa  # formatted reference(s); --inline for in-text
$Z bibtex 2XEZCM8E                     # BibTeX via Better BibTeX (item or citation keys)
$Z bibtex bernsteinImpactOpenWorkspace2018a --translator "Better BibLaTeX"
$Z attachments 2XEZCM8E                # attachment file paths
```

Output lines look like `KEY  [itemType] Authors (Year) Title  @citationKey`. Use the 8-char `KEY` for follow-up calls.

## Workflow

1. Find items with `search` (add `--fulltext` if a title search misses), `recent`, or `collections` → `collection`.
2. Inspect with `get`; read content with `fulltext` (prefer this over opening PDFs; it is already extracted). For long papers, start with the default 20k chars and fetch more only if needed.
3. When quoting or summarising, cite the item (author, year, title) and keep the item key so the user can find it.
4. For bibliographies use `cite` (CSL styles) or `bibtex`.

## Notes and limits

- **Read-only.** The local API cannot create or edit items. Don't promise writes; tell the user to do it in Zotero (or set up the zotero.org web API with a key).
- Native export formats (`format=bibtex|ris|csljson`) return HTTP 500 in this Zotero version; use `bibtex` (Better BibTeX) instead.
- `fulltext` only works for attachments Zotero has indexed. If empty, the PDF path is shown by `children`/`attachments`, but `~/Zotero` may be blocked by the nono sandbox. In that case tell the user to restart with `nono run --profile pi --allow ~/Zotero -- pi`.
- Raw API is available for anything else, e.g. `curl -s "http://localhost:23119/api/users/0/items/KEY?format=json"`; endpoints follow the Zotero Web API v3 (`/items`, `/items/top`, `/collections/KEY/items`, `/searches`, `/tags`, `?q=&qmode=everything&tag=&itemType=&sort=&limit=&start=`).
- "Cannot reach Zotero" → Zotero isn't running or Settings → Advanced → "Allow other applications on this computer to communicate with Zotero" is off.
