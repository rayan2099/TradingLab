# Obsidian workflow

Obsidian is an optional local Markdown interface, not an agent runtime or separate database. Agents without Obsidian use the same files directly. No plugin or paid sync is required.

## Owner setup
Install Obsidian from https://obsidian.md/download and choose Open folder as vault; select the TradingLab repository root on the intended branch. Open TRADINGLAB_HOME.md. Use core Search, Backlinks, Graph view and Bookmarks. Bookmark the home note. Use standard Markdown relative links for portable notes; the home note uses vault-relative wikilinks.

Keep Obsidian workspace settings local (do not commit .obsidian/ or .trash/). Do not enable external sync for private research or secrets without explicit approval. Git synchronizes approved Markdown/code only. Never store secrets in notes. Do not open held-out answer files in development agents.

## Agent workflow
Follow [AGENTS](../AGENTS.md) on every session. Existing canonical documents remain in their original locations. Add new notes only when needed, link to canonical evidence, and use the [session template](templates/AGENT_SESSION.md). Avoid parallel edits to the same state/roadmap document; coordinate or reconcile on a separate branch. Do not auto-merge or auto-push local vault changes.

## Source hierarchy
Teacher evidence and verified rule registry govern methodology; reproducible experiment artifacts govern measured results; decision log records approved decisions; current state and roadmap summarize those sources. Session notes are historical evidence, not overriding authority. Obsidian graph links are navigation, not validation.

## Freshness
At session start compare narrative dates and referenced commits with current HEAD and registries. At closeout update the canonical documents and append a session note. Do not carry forward an obsolete blocker or test count as current fact.
