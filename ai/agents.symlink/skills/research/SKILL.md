---
name: background-research
description: Investigate a question against high-trust primary sources and capture the findings as a Markdown file in the repo. Use when the user wants a topic researched, docs or API facts gathered, or reading legwork delegated to a background agent.
---

Spin up a **background agent** to do the research, so you keep working while it reads. Start it with a fresh context window.

Its job:

1. Investigate the question against **primary sources** (official docs, source code, specs, first-party APIs), not a secondary write-up of them. Follow every claim back to the source that owns it. Include evidence from the current context and project. If you have access, use the zotero database and the user's library. 
2. Assess the strength of each source and its evidence for claims (peer reviews, reputation of author, public discussions of results). Discard and ignore any AI-generated sources. 
3. Note any sources that you don't have access to, like research papers behind a paywall, to which the user may provide access at a later time.
4. Write the findings to a single Markdown file, citing each claim's source. For each source cite the URL and an identifier (ISBN, DOI, arXiv ID or similar), if available.
5. Save it where the repo already keeps such notes; match the existing convention, and if there is none, put it somewhere sensible and say where.
