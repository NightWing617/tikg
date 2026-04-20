# 11 — Deployment Architecture

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.0
**Date:** March 2026
**Status:** DRAFT

---

## Infrastructure Stack

TIKG is designed as a **local-first application** running on a single developer machine. There is no cloud infrastructure in the MVP. All data remains on-device.

### MVP Stack (Phase 1–5)

| Layer | Technology | Deployment |
|-------|-----------|-----------|
| Application runtime | Python 3.12 | Local venv / uv |
| LLM API | Anthropic API (claude-sonnet-4, claude-haiku-4) | External (HTTPS) |
| Embedding model | Ollama + nomic-embed-text v1.5 | Local process (port 11434) |
| Primary database | SQLite 3.38+ with FTS5 and sqlite-vec | Local file: `data/tikg.db` |
| Graph database | Kuzu (embedded) | Local directory: `data/kuzu_graph/` |
| File storage | Local filesystem | Local directory: `data/` |
| CLI | Typer + Rich | `tikg` command via pip install |

### Phase 6 Stack (Web Interface)

| Layer | Technology | Deployment |
|-------|-----------|-----------|
| API backend | FastAPI + uvicorn | Local process (port 8000) |
| Frontend | Minimal React or plain HTML/JS | Served by FastAPI or Vite dev server |
| Streaming | Server-Sent Events (SSE) | FastAPI streaming response |

### Phase 3+ Migration Stack (> 300k fragments)

| Layer | Replacement | Migration Effort |
|-------|------------|----------------|
| sqlite-vec | Qdrant (local Docker, port 6333) | Low — VectorSearcherTool abstraction |
| SQLite | PostgreSQL + pgvector | Medium — schema migration + connection string |
| Kuzu | Hosted Kuzu or Neo4j | Low — CypherQuery interface unchanged |

---

## Setup Instructions

Step-by-step instructions to get TIKG running from scratch on a new machine.

### Prerequisites

- Python 3.12+
- [Ollama](https://ollama.ai) installed and running (for local embeddings)
- Anthropic API key (for LLM features)

### 1. Clone and Install

```bash
git clone https://github.com/<your-org>/tikg.git
cd tikg
python -m venv .venv
source .venv/bin/activate       # macOS/Linux
# .venv\Scripts\activate        # Windows

pip install -e ".[test]"
```

### 2. Pull Embedding Model

```bash
ollama pull nomic-embed-text
ollama serve                    # Start Ollama if not already running (port 11434)
```

### 3. Configure Environment

```bash
cp .env.example .env.production
# Edit .env.production and set:
#   ANTHROPIC_API_KEY=sk-ant-...
#   VOYAGE_API_KEY=...  (optional — used as embedding fallback only)
```

### 4. Initialize the Database

```bash
TIKG_ENV=production tikg init
# Creates data/tikg.db with all tables and FTS5/vec0 extensions
# Creates data/kuzu_graph/ directory and schema
```

### 5. Verify Installation

```bash
TIKG_ENV=production tikg stats
# Should show: Fragment Store: 0 fragments, no errors
```

### 6. Run Your First Ingestion

```bash
cp ~/Downloads/conversations.json data/raw/
TIKG_ENV=production tikg ingest data/raw/conversations.json
```

### Development Setup (no API costs)

```bash
cp .env.example .env.development
# Uses claude-haiku-4 by default for reduced cost
TIKG_ENV=development tikg init
TIKG_ENV=development pytest tests/unit/
```

---

## Environment Definitions

### Development Environment

```bash
# .env.development
ANTHROPIC_API_KEY=sk-ant-...
VOYAGE_API_KEY=                         # Optional — use Ollama in dev
PRIMARY_LLM_MODEL=claude-haiku-4-5-20251001  # Use cheaper model in dev
LIGHTWEIGHT_LLM_MODEL=claude-haiku-4-5-20251001
EMBEDDING_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
DB_PATH=./data/dev_tikg.db
KUZU_PATH=./data/dev_kuzu_graph
PROCESSED_DATA_PATH=./data/dev_processed
MAX_FRAGMENTATION_CONCURRENCY=3         # Reduced to conserve API credits
LOG_LEVEL=DEBUG
ENABLE_PROMPT_CACHING=false             # Disable caching in dev for cleaner debugging
```

Purpose: Day-to-day development and testing. Uses claude-haiku-4 to minimize API costs during iteration. Separate database from production data.

### Test Environment

```bash
# .env.test  (loaded automatically by pytest via pydantic-settings)
ANTHROPIC_API_KEY=sk-ant-...            # Or test key with low limits
EMBEDDING_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
DB_PATH=                                # Overridden by conftest.py tmp_path fixture
KUZU_PATH=                              # Overridden by conftest.py
LOG_LEVEL=WARNING
MAX_FRAGMENTATION_CONCURRENCY=2
```

Purpose: Unit and integration tests. DB path overridden per-test. LLM calls mocked in unit tests; real API used in integration tests.

### Production Environment

```bash
# .env.production  (gitignored)
ANTHROPIC_API_KEY=sk-ant-...
VOYAGE_API_KEY=pa-...
PRIMARY_LLM_MODEL=claude-sonnet-4-20250514
LIGHTWEIGHT_LLM_MODEL=claude-haiku-4-5-20251001
EMBEDDING_PROVIDER=ollama
OLLAMA_HOST=http://localhost:11434
DB_PATH=./data/tikg.db
KUZU_PATH=./data/kuzu_graph
PROCESSED_DATA_PATH=./data/processed
MAX_FRAGMENTATION_CONCURRENCY=10
LOG_LEVEL=INFO
ENABLE_PROMPT_CACHING=true
ENABLE_STREAMING=true
```

Purpose: Real production data. Uses claude-sonnet-4 for full quality. Prompt caching enabled to minimize API costs.

### Environment Selection

```python
# core/config.py

import os
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    environment: str = "development"  # Set via TIKG_ENV env variable

    @classmethod
    def load(cls) -> "Settings":
        env = os.getenv("TIKG_ENV", "development")
        return cls(_env_file=f".env.{env}")
```

```bash
# Run in production mode
TIKG_ENV=production tikg ingest ./exports/latest.zip

# Run tests
TIKG_ENV=test pytest tests/
```

---

## CI/CD Pipeline Description

TIKG uses GitHub Actions for CI. There is no CD (no deployment target beyond the local machine).

### CI Workflow (`.github/workflows/ci.yml`)

```yaml
name: CI

on:
  push:
    branches: [main, develop]
  pull_request:
    branches: [main]

jobs:
  lint:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with:
          python-version: "3.12"
      - run: pip install ruff mypy
      - run: ruff check .
      - run: mypy tikg/ --ignore-missing-imports

  spec-validation:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with:
          python-version: "3.12"
      - run: pip install -e .
      - run: python tools/validate_specs.py --fail-on-error
      # Fails CI if any spec doc has FAIL status

  unit-tests:
    runs-on: ubuntu-latest
    needs: [lint]
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with:
          python-version: "3.12"
      - run: pip install -e ".[test]"
      - name: Install sqlite-vec
        run: pip install sqlite-vec
      - run: TIKG_ENV=test pytest tests/unit/ -v --cov=tikg --cov-report=xml --cov-fail-under=80
      - uses: codecov/codecov-action@v3

  integration-tests:
    runs-on: ubuntu-latest
    needs: [unit-tests]
    env:
      ANTHROPIC_API_KEY: ${{ secrets.ANTHROPIC_API_KEY_TEST }}
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v4
        with:
          python-version: "3.12"
      - run: pip install -e ".[test]"
      - run: TIKG_ENV=test pytest tests/integration/ -v --timeout=120
```

### Branch Strategy

```
main          → Production-ready code only. Requires PR + CI pass.
develop       → Integration branch. Feature branches merge here first.
feature/*     → Individual feature work.
fix/*         → Bug fixes.
```

### Pre-commit Hooks (`.pre-commit-config.yaml`)

```yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.3.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format
  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: check-json
      - id: check-yaml
      - id: end-of-file-fixer
      - id: trailing-whitespace
      - id: check-added-large-files
        args: [--maxkb=500]
```

---

## Scaling Triggers

| Trigger | Condition | Action |
|---------|-----------|--------|
| Vector DB migration | fragment count > 250,000 | Replace sqlite-vec with Qdrant (local Docker). Update `VectorSearcherTool` config. Run re-indexing script. |
| DB migration | fragment count > 1,000,000 | Migrate SQLite to PostgreSQL + pgvector. Update connection string. |
| Concurrency increase | ingestion > 8 hours for typical run | Increase `MAX_FRAGMENTATION_CONCURRENCY` (check API rate limits first). |
| Ollama capacity | embedding throughput < 100 texts/min | Add second Ollama instance or switch to Voyage AI primary. |
| Kuzu performance | graph query > 500ms for 2-hop traversal | Upgrade Kuzu version; evaluate hosted Kuzu. |
| Storage capacity | `data/` directory > 4GB | Archive old raw exports; consider compression for processed JSON files. |

---

## Rollback Plan

### Database Rollback

SQLite databases are single files. Rollback procedure:

```bash
# Before any major migration or bulk operation:
cp data/tikg.db data/tikg.db.backup_$(date +%Y%m%d_%H%M%S)
cp -r data/kuzu_graph/ data/kuzu_graph.backup_$(date +%Y%m%d_%H%M%S)/

# To rollback:
mv data/tikg.db data/tikg.db.failed
cp data/tikg.db.backup_20260310_090000 data/tikg.db
rm -rf data/kuzu_graph/
cp -r data/kuzu_graph.backup_20260310_090000/ data/kuzu_graph/
```

### Code Rollback

Standard git rollback:

```bash
git revert HEAD              # For last commit
git checkout v1.0.0          # For specific version tag
```

### Ingestion Run Rollback

If an ingestion run produces low-quality fragments:

```bash
# Remove all fragments from a specific ingestion run
tikg rollback-run RUN_f5e4d3c2b1a0

# This soft-deletes fragments (sets is_deleted=1) and removes graph edges
# associated with that run. Does not physically delete rows.
```

### Prompt Version Rollback

If a new prompt version degrades quality:

```bash
# Revert PROMPT_VERSIONS in core/config.py
# Re-extract affected fragments:
tikg re-extract --prompt-version v1.1 --revert-to v1.0
```

---

## Backup Strategy

### What to Back Up

| Artifact | Path | Frequency | Priority |
|----------|------|-----------|----------|
| SQLite database | `data/tikg.db` | Before every major operation | CRITICAL |
| Kuzu graph | `data/kuzu_graph/` | Before every major operation | CRITICAL |
| Raw exports | `data/raw/` | After each new import | HIGH |
| Environment config | `.env.production` | After any key rotation | CRITICAL |
| Processed conversations | `data/processed/` | Weekly | MEDIUM |

### Manual Backup (Recommended Before Migrations)

```bash
# Backup before any schema migration, bulk re-extraction, or version upgrade
BACKUP_TS=$(date +%Y%m%d_%H%M%S)
cp data/tikg.db "data/backups/tikg_${BACKUP_TS}.db"
cp -r data/kuzu_graph/ "data/backups/kuzu_graph_${BACKUP_TS}/"
```

### Automated Backup (Cron)

Add to crontab for weekly automated backups:

```bash
# crontab -e
0 2 * * 0 cd /path/to/tikg && TIKG_ENV=production tikg backup --dest data/backups/
```

The `tikg backup` command:
1. Creates a timestamped copy of `tikg.db` using `VACUUM INTO` (non-blocking)
2. Copies `kuzu_graph/` directory
3. Prunes backups older than 30 days (configurable via `BACKUP_RETENTION_DAYS`)

### Backup Verification

```bash
# Verify a backup is valid
sqlite3 data/backups/tikg_20260310_020000.db "PRAGMA integrity_check;"
# Expected output: ok
```

### Off-Machine Backup

For an additional safety copy, back up to an external drive or cloud storage:

```bash
# macOS Time Machine covers ~/Desktop automatically if configured
# Manual: rsync to external drive
rsync -av data/backups/ /Volumes/ExternalDrive/tikg-backups/
```

---

## Dependency Map

### Python Package Dependencies

```toml
# pyproject.toml

[project]
name = "tikg"
version = "1.0.0"
requires-python = ">=3.12"

dependencies = [
    "anthropic>=0.40.0",          # Anthropic SDK
    "pydantic>=2.6.0",            # Schema validation
    "pydantic-settings>=2.2.0",   # Config management
    "typer>=0.12.0",              # CLI framework
    "rich>=13.7.0",               # Terminal formatting
    "tiktoken>=0.6.0",            # Token counting
    "httpx>=0.27.0",              # Async HTTP (Ollama, Voyage)
    "sqlite-vec>=0.1.0",          # Vector search extension
    "kuzu>=0.4.0",                # Graph database
    "numpy>=1.26.0",              # Embedding operations
    "scikit-learn>=1.4.0",        # Clustering (HDBSCAN/k-means)
    "tenacity>=8.2.0",            # Retry logic
    "python-dotenv>=1.0.0",       # .env file loading
]

[project.optional-dependencies]
web = [
    "fastapi>=0.110.0",
    "uvicorn>=0.27.0",
    "sse-starlette>=1.8.0",
]
test = [
    "pytest>=8.0.0",
    "pytest-asyncio>=0.23.0",
    "pytest-cov>=4.1.0",
    "pytest-timeout>=2.3.0",
    "respx>=0.21.0",              # Mock httpx for API testing
]
```

### External Service Dependencies

| Service | Required | Fallback | Version |
|---------|----------|---------|---------|
| Anthropic API | YES (for LLM features) | None | Latest |
| Ollama | YES (for embeddings) | Voyage AI | ≥ 0.1.27 |
| nomic-embed-text model | YES | voyage-3 | v1.5 |
| Voyage AI | NO (fallback only) | Ollama | Latest |

---

## Validation Checklist

- [x] Infrastructure stack table covers MVP, Phase 6, and migration stacks separately
- [x] Three environments defined: development, test, production with specific config differences
- [x] CI workflow includes: lint, spec-validation, unit tests, integration tests
- [x] Branch strategy defined
- [x] Pre-commit hooks configured
- [x] Scaling triggers have specific numeric thresholds and specific actions
- [x] Database rollback procedure is concrete (exact commands)
- [x] Code rollback procedure specified
- [x] Ingestion run rollback mechanism described
- [x] Prompt version rollback mechanism described
- [x] All Python dependencies listed with version constraints in pyproject.toml format
- [ ] Docker Compose file for Phase 3+ Qdrant not yet written — pending scale trigger
- [ ] Backup automation (cron job) not yet scripted — manual backup procedure documented
