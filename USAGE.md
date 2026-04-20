# Usage Guide

## Ingesting conversations

### Claude.ai export

1. Go to claude.ai → Settings → Export data
2. Download the ZIP file
3. Run: `tikg ingest ~/Downloads/claude-export.zip`

### ChatGPT export

1. Go to ChatGPT → Settings → Data controls → Export data
2. Download and extract the ZIP
3. Run: `tikg ingest ~/Downloads/conversations.json`

### Batch ingest (directory)

```bash
tikg ingest ~/exports/claude_conversations/
```

All `.json` and `.zip` files in the directory are processed.

---

## Querying your knowledge

```bash
# Basic semantic query
tikg query "What do I know about RAG pipeline design?"

# Filter by domain
tikg query "embedding models" --domain "AI Engineering"

# Filter by project
tikg query "betting strategy" --project "Horse Racing AI"

# Filter by date
tikg query "architecture decisions" --since 2025-01-01

# Change output format
tikg query "steps for sepsis management" --format bullet
tikg query "trading strategy evolution" --format timeline

# Control fragment count
tikg query "knowledge graph databases" --top-k 20
```

### Reading the output

- `[KF_abc123...]` — inline citation linking the claim to a specific fragment
- `Coverage: 80%` — fraction of retrieved fragments actually cited
- `Audit: PASS` — all citations refer to valid retrieved fragments
- `Audit: WARN` — one or more citations reference fragments not in the retrieved set

---

## Generating insights

```bash
# Full digest (balanced across all insight types)
tikg insight --type DIGEST

# Find knowledge gaps
tikg insight --type GAP

# Temporal patterns in your knowledge acquisition
tikg insight --type TEMPORAL

# Project-specific analysis
tikg insight --type PROJECT --project "TIKG"

# Topic cluster analysis
tikg insight --type CLUSTER

# Scope to a domain
tikg insight --type GAP --scope "Clinical Medicine"
```

---

## Database statistics

```bash
tikg stats
```

Shows: fragment count, conversation count, data class breakdown, embedded count, graph edges, database size.

---

## Maintenance

### Re-embed queued fragments

CLINICAL fragments queue with `needs_reindex=1` when Ollama is unavailable. Once Ollama is running:

```bash
tikg maintenance reindex-dirty
tikg maintenance reindex-dirty --limit 500  # Process 500 at a time
```

### Prune old logs

```bash
tikg maintenance prune-logs --days 30
```

### Backup

```bash
tikg backup --dest ~/backups/tikg_$(date +%Y%m%d).db
```

Uses SQLite's `VACUUM INTO` for a consistent, non-blocking backup.

---

## Manual data class override

If a fragment was misclassified:

```bash
# Upgrade to CLINICAL (triggers reindex to Ollama)
tikg tag --fragment KF_abc123def456 --data-class CLINICAL

# Downgrade from CLINICAL
tikg tag --fragment KF_abc123def456 --data-class PERSONAL
```

---

## Obsidian sync

Export non-CLINICAL fragments to your Obsidian vault:

```python
from interfaces.obsidian_sync.exporter import export_all

export_all(
    db_path="data/tikg.db",
    vault_path="~/Documents/ObsidianVault",
)
```

This exports each fragment as a markdown file with YAML frontmatter, organised by domain into subdirectories. CLINICAL fragments are excluded by default.

---

## Multi-turn sessions

The query pipeline accepts a `session_context` list of already-seen fragment IDs. This prevents the same fragment from appearing in consecutive answers within a conversation session. Manage this at the application layer:

```python
session = []
result = await supervisor.run_query(query="...", session_context=session)
session.extend(result.final_output.get("source_fragments", []))
```
