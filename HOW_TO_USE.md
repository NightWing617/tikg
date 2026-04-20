# How to Use TIKG

TIKG is a personal memory system for your AI conversations. Every time you've worked through a problem with Claude or ChatGPT — designing a system, reasoning through a clinical decision, learning a concept — that thinking is locked away in a chat export. TIKG converts those conversations into searchable, structured knowledge you can query like a second brain.

---

## The Core Idea

When you ingest a conversation, TIKG:

1. Breaks it into meaningful chunks (discussion blocks)
2. Extracts **atomic knowledge fragments** — one idea each, clearly stated
3. Classifies each fragment by domain, project, and privacy level
4. Generates a vector embedding so it can be found by meaning, not just keywords
5. Detects relationships between fragments across different conversations

After ingestion, you can ask questions in plain English and get synthesised answers grounded in your own past thinking — with citations back to the original fragments.

---

## Mental Model: What Is a Fragment?

A fragment is a single distilled insight. For example, from a conversation about RAG pipelines, the fragmentation agent might extract:

> "Reciprocal Rank Fusion (RRF) combines dense vector search and BM25 results using the formula score(d) = Σ 1/(k + rank_i) where k=60. It outperforms weighted averaging because it is robust to score distribution differences between retrievers."

Each fragment gets:
- A unique ID (`KF_abc123...`)
- A domain tag (`AI Engineering`)
- A project tag (if applicable)
- A data class: `PUBLIC`, `PERSONAL`, or `CLINICAL`
- A 768-dimension vector embedding for semantic search

---

## First-Time Setup

```bash
# 1. Install dependencies
pip install -e ".[test]"

# 2. Copy and configure your environment
cp .env.example .env.development
# Edit .env.development: add ANTHROPIC_API_KEY (or set a local Gemma model — see OLLAMA_SETUP.md)

# 3. Start Ollama (required for embeddings)
ollama serve
ollama pull nomic-embed-text:v1.5

# 4. Initialise the databases
tikg init
```

See [INSTALL.md](INSTALL.md) for full setup. See [OLLAMA_SETUP.md](OLLAMA_SETUP.md) to run entirely locally with Gemma 4.

---

## The Three Core Workflows

### 1. Ingest — Build the knowledge base

Export your conversations and feed them to TIKG. Do this whenever you've had a conversation worth keeping.

**From Claude.ai:**
- Settings → Export data → download the ZIP
```bash
tikg ingest ~/Downloads/claude-export.zip
```

**From ChatGPT:**
- Settings → Data controls → Export data → download and extract
```bash
tikg ingest ~/Downloads/conversations.json
```

**Batch ingest (whole folder):**
```bash
tikg ingest ~/exports/
```

TIKG deduplicates by content hash — safe to re-ingest the same files.

---

### 2. Query — Retrieve and synthesise

Ask questions in plain English. TIKG runs hybrid search (semantic + keyword + graph) across all your fragments and synthesises a grounded answer.

```bash
tikg query "What have I learned about RAG pipeline design?"
tikg query "How did I approach the sepsis management algorithm?"
tikg query "What trading edge ideas have I explored?"
```

**Filter to a domain or project:**
```bash
tikg query "embedding models" --domain "AI Engineering"
tikg query "position sizing" --project "Horse Racing AI"
tikg query "antibiotic prescribing" --domain "Clinical Medicine"
```

**Filter by date:**
```bash
tikg query "architecture decisions" --since 2025-01-01
```

**Change output format:**
```bash
tikg query "steps for TIKG ingestion pipeline" --format bullet
tikg query "how my RAG thinking evolved" --format timeline
```

**Reading the output:**
- `[KF_abc123]` — inline citation, each claim is traceable to a specific fragment
- `Coverage: 80%` — how many of the retrieved fragments were actually used
- `Audit: PASS` — all citations are valid; `WARN` means a citation drifted

---

### 3. Insight — Understand your knowledge at a meta level

Rather than asking a specific question, insight mode analyses the entire graph and surfaces patterns.

```bash
# Broad weekly/monthly digest — good starting point
tikg insight --type DIGEST

# Where are the gaps? Topics I've raised but never resolved
tikg insight --type GAP

# What am I learning over time? Emerging and fading interests
tikg insight --type TEMPORAL

# How are my fragments clustered? What topics group together?
tikg insight --type CLUSTER

# Progress and coverage within a specific project
tikg insight --type PROJECT --project "TIKG"

# Scope any insight to a domain
tikg insight --type GAP --scope "Clinical Medicine"
```

Each insight comes with a confidence score and actionable next steps.

---

## Ideas for How to Use It

### As a doctor + AI builder, specific workflows that make sense:

**Weekly review:**
```bash
tikg ingest ~/Downloads/latest_claude_export.zip
tikg insight --type DIGEST
```
Spend five minutes seeing what you've been thinking about, what clusters are forming, and what questions are unresolved.

**Before a difficult clinical decision:**
```bash
tikg query "POCUS in septic shock" --domain "Clinical Medicine" --format bullet
tikg query "vasopressor selection in distributive shock"
```
Not a substitute for clinical judgement — but a way to resurface your own past reasoning quickly.

**Building on past AI project work:**
```bash
tikg query "what embedding approaches have I explored"
tikg query "why did I choose SQLite over Postgres"
tikg query "what LLM prompting techniques have worked for structured extraction"
```
Before starting a new project, surface what you already know.

**Cross-domain synthesis:**
```bash
tikg query "decision-making under uncertainty" --top-k 20
```
TIKG doesn't know that clinical triage and trading risk management are different domains — it will surface fragments from both. Often useful.

**Reviewing a specific project:**
```bash
tikg insight --type PROJECT --project "TIKG"
tikg query "what architectural decisions did I make in TIKG and why"
```

---

## Maintenance Rhythm

| Task | When | Command |
|------|------|---------|
| Ingest new exports | After any conversation worth keeping | `tikg ingest <path>` |
| Full digest insight | Weekly | `tikg insight --type DIGEST` |
| Reindex CLINICAL fragments | After Ollama outage or restart | `tikg maintenance reindex-dirty` |
| Backup | Monthly | `tikg backup --dest ~/backups/tikg_$(date +%Y%m%d).db` |
| Prune old logs | Monthly | `tikg maintenance prune-logs --days 30` |
| Check health | Any time | `tikg stats` |

---

## Privacy: What Leaves Your Machine

| Data class | Who assigns it | Embedding | LLM synthesis |
|------------|----------------|-----------|---------------|
| `PUBLIC` | MetadataAgent | Ollama (local) | Anthropic API |
| `PERSONAL` | MetadataAgent | Ollama (local) | Anthropic API |
| `CLINICAL` | MetadataAgent (conservative) | **Ollama only — never external** | Anthropic API |

CLINICAL is detected automatically from drug names, dosages, clinical scores, and patient-related language. It over-classifies by design. If a fragment was wrongly classified:

```bash
tikg tag --fragment KF_abc123 --data-class PERSONAL
```

If you are running fully locally (Gemma 4 via Ollama + `EMBEDDING_PROVIDER=ollama`), nothing leaves your machine at any stage.

---

## Exporting to Obsidian

Non-CLINICAL fragments can be synced to your Obsidian vault:

```python
from interfaces.obsidian_sync.exporter import export_all

export_all(
    db_path="data/tikg.db",
    vault_path="~/Documents/ObsidianVault",
)
```

Each fragment becomes a markdown file with YAML frontmatter, organised into domain subdirectories. This lets you browse and link fragments in Obsidian while using TIKG for semantic search.

---

## What TIKG Is Not

- Not a chat interface — queries return synthesised answers, not a conversation
- Not a document store — it processes AI conversation exports, not arbitrary PDFs or notes
- Not cloud software — single-user, local-first, no web server required
- Not a replacement for primary sources — all synthesis is grounded in your own past conversations, not the broader internet

---

## Scaling Notes

The current stack (SQLite + sqlite-vec + Kuzu) handles well up to ~300,000 fragments. Beyond that, migrate the vector store to Qdrant (local Docker). At 10 fragments per conversation and 1,000 conversations, you have ~10,000 fragments — well within range for years of use.
