---
name: zotero-import
description: Build a Zotero import folder (RIS file plus attached PDFs and other files) from DOIs, URLs, web clippings or hand-written metadata, for the user to import with File → Import. Use when the user wants sources, papers or references added to Zotero, or wants an import file for Zotero.
---

# Zotero import builder

Create an import folder for the user to import new data into Zotero. The folder contains:

```
<out>/
  import.ris        # one record per item, attachments as relative L1 paths
  files/            # attached files, prefixed with the item number
```

## Workflow

Work in these phases:

1. Collect sources
2. Collect files for the sources. May require user interaction.
3. Build the export
4. Provide import instructions



## Helper

Stdlib-only Python. Run it with `-I`. The path is relative to this skill's directory:

```sh
Z="python3 -I <skill-dir>/scripts/zimport.py"
$Z doi 10.1234/abcd 10.5678/efgh > doi.json        # metadata from doi.org (CSL-JSON → spec items)
$Z clip notes/*.md [--attach] > clip.json           # spec items from Obsidian Web Clipper notes
$Z download https://host/paper.pdf work/files/x.pdf # refuses to save HTML pretending to be a PDF
$Z build spec.json --out <out>                      # writes <out>/import.ris + <out>/files/
```

## Spec format

`build` reads a JSON list. Every field except `title` is optional:

```json
[{
  "type": "journalArticle",
  "title": "…",
  "authors": [{"family": "Doe", "given": "J"}, {"literal": "Some Organisation"}],
  "editors": [],
  "date": "2024-03-15",
  "container": "Journal / website / book title",
  "volume": "12", "issue": "3", "pages": "45-67",
  "doi": "10.…", "url": "https://…", "accessed": "2026-01-01",
  "publisher": "…", "place": "…", "issn_isbn": "…", "language": "en",
  "abstract": "…",
  "tags": ["…"],
  "notes": ["becomes a child note"],
  "files": ["work/files/paper.pdf", {"path": "/abs/page.html", "title": "Snapshot"}]
}]
```

- `type` is a Zotero item type: `journalArticle book bookSection conferencePaper report thesis webpage blogPost newspaperArticle magazineArticle statute case preprint document manuscript dataset videoRecording podcast`.
- Relative `files` paths are resolved against the spec file's folder. `build` copies the files into `<out>/files/` and warns about missing files and fake PDFs. It never fails silently, so read its warnings.
- Keys starting with `_` (e.g. `_source` from `clip`) are ignored. Use them for bookkeeping.

## Workflow phases

### 1. Collect sorces

1. **Collect the sources** the user named: DOIs, URLs, clipping notes, or a list.
2. **Metadata:**
  - With a DOI: use `doi`. It gives the most complete records.
  - Without a DOI: use `clip`, or write the item by hand from the page.
  - Mixed: merge the results into one `spec.json` in a work folder. `clip` output carries the URL and access date; `doi` output carries journal, volume and pages. Prefer `doi` fields and keep the clip's `accessed`.

Only add sources that aren't yet in zotero. If you can't check, tell the user.

### 2. Collect files

Try to find an PDF or HTML file for each source.

1. **Check for existing files**. If there is an existing file in the current context or project, attach it.
2. **Ask the user if they want to download open access papers**. If yes, try theopen-access PDF with `download`. Check the DOI landing page, PubMed Central (`…/pmc/articles/PMCxxxx/pdf/`) or the publisher's PDF link. Don't attempt to download paywalled content. If it says "not a PDF", the paper is probably paywalled.
3. **For paywalled papers and other unavailable files:** 
  - Ask if the user can provide the files. 
  - Give the user a list. Include identifiers (e.g. DOI) and links, if you have them. 
  - Name a location to put the files. 
  - The user can use any file name, don't require files to be renamed.
4. **Web pages / laws / grey literature:** attach a saved copy if one exists (HTML, PDF, or clipping Markdown via `clip --attach`).

Never attach files the user didn't ask for, and never upload anything. Downloads use only public URLs and DOIs.

### 3. Build the export

1. **Folder location**: If the current repo has a convention for such files, use it unless the user wants it elsewhere. Otherwise create a subfolder in `~/Downloads/agent-exports`.
2. **Build the output** according to the instructions above

### 4. Provide import instructions

Give the user the following information:

- **Tell the user the path to the import folder**
- The user imports it with **File → Import… → A file → `import.ris`**. In the wizard they should choose **"Place imported collections and items into new collection"** and set file handling to **"Copy files to the Zotero storage folder"**. After that the import folder can be deleted.
- **Report** the following:
  - the item count
  - which items have files
  - which have metadata only, and why

## Notes

- Zotero's RIS import resolves relative `L1` paths against the location of `import.ris`, so keep `import.ris` and `files/` together.
- Author strings in Vancouver style (`Allen E, Singh K`) and in `Last, First` form are recognised by `clip`. Check the result for organisations and odd names.
- Don't retry downloads more than twice. Don't attempt to circumvent bot blocks.
