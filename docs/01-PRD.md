# 01 — Product Requirements Document (PRD)

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.1
**Author:** Kyle Bryce Khedun
**Date:** April 2026
**Status:** COMPLETE
**Changelog:** v1.1 — Added FR-11 (Async Capture Queue); updated NFR-03 (Data Privacy) to include DataClass enforcement; updated Non-Goals to clarify mobile capture deferral. Resolves audit issues R9, R10.

---

## Executive Summary

The Time-Indexed Knowledge Graph (TIKG) is a personal cognitive infrastructure system that transforms exported AI conversations into a structured, searchable, and evolving second brain. The system converts raw chat logs into atomic intellectual fragments indexed across time, intellectual domain, project, and conceptual relationships. These fragments are embedded into a vector space and stored in a hybrid knowledge graph that supports semantic retrieval, cross-conversation synthesis, and AI-assisted reasoning.

The core motivation is to extract maximum intellectual value from AI conversations, which currently represent thousands of hours of thinking, planning, learning, and architectural design — but remain inaccessible because they are stored as isolated linear chat histories. TIKG converts this archive into compounding intellectual capital.

The system is designed for a single primary user (the author) and is explicitly scoped as personal cognitive infrastructure, not a multi-tenant SaaS product. The MVP is a local-first Python application with a CLI interface. The long-term vision is a personal cognitive operating system where AI agents reason over the user's full intellectual history.

---

## Problem Statement

AI conversations increasingly function as an extension of human cognition. Users design systems, learn complex topics, plan projects, debug architectures, and synthesize research — all inside AI chat sessions. Over time, this produces an extraordinarily valuable intellectual dataset.

The problem is that most AI platforms store this as linear chat histories with no semantic structure. This creates five compounding failure modes:

**2.1 Linear Conversation Storage**
Ideas are buried inside long conversations. There is no way to retrieve a specific insight without reading through the entire chat.

**2.2 Fragmented Knowledge**
Related ideas exist across many separate conversations but remain unconnected. A user who discussed vector databases in ten different conversations has no way to synthesize those ten discussions.

**2.3 Limited Search**
Keyword search cannot capture conceptual relationships. Searching for "RAG" does not return conversations that discussed "retrieval augmented generation" using different terminology.

**2.4 No Temporal Insight**
The evolution of thinking over weeks or months cannot be tracked. There is no visibility into how ideas developed, which topics are gaining intellectual investment, or where thinking has stalled.

**2.5 No AI-Ready Structure**
Large language models cannot effectively reason over thousands of conversation messages without structured retrieval. The raw chat format is not an efficient context format for AI synthesis.

---

## Goals and Non-Goals

### Goals

- Convert exported AI conversations into atomic, semantically coherent knowledge fragments
- Index fragments across time, domain, project, and conceptual dimensions
- Enable semantic search that retrieves fragments by meaning, not just keywords
- Build a knowledge graph connecting related fragments with typed edges
- Enable AI-driven synthesis of fragments into coherent answers and project summaries
- Detect knowledge gaps and emerging intellectual themes
- Support long-term intellectual compounding through continuous ingestion

### Non-Goals (v1.0)

- Multi-user or team collaboration features
- Real-time conversation capture (export-based only in v1.0)
- Mobile application (native app — deferred; lightweight iPhone HTTP capture pathway is defined as Phase 7)
- Cloud hosting or SaaS deployment
- Integration with external knowledge bases (Wikipedia, academic papers, etc.)
- Automatic conversation capture via browser extension
- Support for AI platforms beyond Claude.ai and ChatGPT (v1.0 scope)

---

## User Personas

### Primary Persona: Bryce (The Builder-Clinician)

**Background:** Medical doctor and AI systems builder. Engages with AI models daily across multiple domains: clinical reasoning, software architecture, trading systems, automation, and cognitive optimization. Has accumulated thousands of AI conversations representing significant intellectual investment.

**Core frustration:** "I've designed this exact system before in a conversation six months ago. I can't find it. I have to redesign it from scratch."

**Primary needs:**
- Retrieve specific architectural decisions from past conversations
- Synthesize all thinking across conversations about a specific project
- Understand how my thinking on a topic has evolved over time
- Identify which projects have strong intellectual foundations vs. shallow exploration
- Find the questions I asked but never answered

**Technical comfort:** High. Can operate a CLI, run Python scripts, manage a local development environment.

**Usage context:** Primarily on desktop/laptop. iPhone for mobile reference. Local-first preferred for privacy.

---

## User Stories

### Core Retrieval
- As a user, I want to query "what do I know about RAG pipeline design?" and receive a synthesized answer grounded in my past conversations
- As a user, I want to search for a specific architectural decision I made in the past and retrieve the full context around it
- As a user, I want to find all fragments related to a specific project regardless of which conversation they appeared in
- As a user, I want to retrieve fragments from a specific time period to understand what I was thinking about then

### Synthesis
- As a user, I want to ask "summarize everything I know about the Horse Racing AI project" and receive a coherent synthesis
- As a user, I want to generate a project brief from scattered conversation fragments
- As a user, I want to see how my understanding of a concept has changed over time
- As a user, I want to identify contradictions in my past thinking

### Knowledge Graph
- As a user, I want to explore how ideas connect to each other across conversations
- As a user, I want to see which fragments a given fragment builds upon
- As a user, I want to discover related ideas I forgot I had explored

### Intelligence & Insight
- As a user, I want to know which of my projects have the most intellectual depth
- As a user, I want to identify knowledge gaps — areas where I have ideas but no implementation thinking
- As a user, I want a weekly digest of what new knowledge was added to my graph
- As a user, I want to see which intellectual themes are recurring across my conversations

### Ingestion
- As a user, I want to ingest a new conversation export with a single CLI command
- As a user, I want incremental ingestion — only new conversations are processed
- As a user, I want the system to detect and skip duplicate conversations automatically
- As a user, I want to see a progress report after each ingestion run

---

## Functional Requirements

### FR-01: Conversation Ingestion
The system shall accept conversation exports from Claude.ai (JSON/ZIP) and ChatGPT (ZIP) formats. The system shall normalize exports to a canonical internal Conversation schema. The system shall detect and skip already-ingested conversations based on content hash.

### FR-02: Knowledge Fragment Extraction
The system shall extract atomic knowledge fragments from conversation segments using LLM-based analysis. Each fragment shall have a type from the defined taxonomy (IDEA, INSIGHT, ARCHITECTURE, STRATEGY, etc.). Each fragment shall be self-contained and understandable without the surrounding conversation.

### FR-03: Metadata Enrichment
Each fragment shall be assigned domain labels from a controlled vocabulary, project associations from a project registry, and semantic concept tags. Each fragment shall be indexed across a temporal hierarchy (year, month, week, day).

### FR-04: Embedding Generation
Each fragment shall be embedded using a consistent embedding model (nomic-embed-text v1.5). Embeddings shall be stored in a vector index supporting approximate nearest-neighbor search. The embedding model version shall be tracked on each fragment.

### FR-05: Knowledge Graph Construction
Fragments shall be stored as nodes in a graph database. Typed edges (RELATES_TO, BUILDS_ON, CONTRADICTS, EXPANDS, USED_IN, INSPIRED_BY) shall be detected and stored between semantically related fragments. Graph traversal shall be available to the retrieval pipeline.

### FR-06: Semantic Search
The system shall support hybrid search combining vector similarity, BM25 full-text search, and graph expansion. Results shall be combined using Reciprocal Rank Fusion. Filters shall be available for domain, project, time range, and fragment type.

### FR-07: RAG Synthesis
The system shall retrieve relevant fragments for a user query and synthesize a grounded response. Every factual claim in a synthesis response shall be attributed to a specific fragment ID. The system shall not introduce information not present in retrieved fragments.

### FR-08: Insight Generation
The system shall analyze the knowledge graph to detect recurring themes, knowledge gaps, emerging project clusters, and temporal patterns. Insight reports shall be generated on demand or on a weekly schedule.

### FR-09: CLI Interface
The system shall provide a CLI supporting at minimum: `tikg ingest <path>`, `tikg query "<text>"`, `tikg insight`, `tikg stats`.

### FR-10: Resumable Ingestion
Long ingestion runs shall be resumable from the last successful conversation. Progress shall be tracked at conversation granularity in the database.

### FR-11: Async Capture Queue (Phase 7 — deferred)
The system shall provide a lightweight capture endpoint that accepts quick inputs (text, voice transcription, structured notes) without running the full LLM pipeline synchronously. Captured items shall be queued for asynchronous processing by the standard ingestion pipeline within 30 minutes of capture. This supports mobile-first capture from iPhone via HTTP POST to a local FastAPI endpoint. See `09-implementation-plan.md` Phase 7 for implementation details.

---

## Non-Functional Requirements

### NFR-01: Query Latency
End-to-end query response (retrieval + synthesis) shall complete within 5 seconds for standard queries against a corpus of up to 200,000 fragments.

### NFR-02: Ingestion Throughput
The system shall process a minimum of 50 conversations per hour during batch ingestion under standard API rate limits.

### NFR-03: Data Privacy
All fragment content shall remain on local storage. Fragment text shall only leave the local machine when transmitted to the Anthropic API for LLM processing (covered by API data policies). Embeddings shall be generated locally via Ollama.

**DataClass enforcement (v1.1):** Fragments classified as `data_class=CLINICAL` shall NEVER be transmitted to any external embedding API. The `embedding_router` enforces this at the code level (not configuration). If Ollama is unavailable for a CLINICAL fragment, the fragment is stored without embedding and queued for retry rather than falling back to an external provider. This satisfies HPCSA guidelines prohibiting transmission of clinical reasoning through external AI APIs. See `12-security-guardrails.md` for the full enforcement specification.

### NFR-04: Storage Efficiency
The system shall operate within 5GB of local storage for a corpus of 200,000 fragments including embeddings (768-dim float32 = ~576MB for embeddings alone).

### NFR-05: Reliability
The ingestion pipeline shall recover from individual conversation failures without aborting the entire run. Fragment extraction failure rate shall be below 2% across standard conversation types.

### NFR-06: Embedding Consistency
All fragments in the vector store shall be embedded with the same model version. The system shall detect and warn on embedding model version drift.

### NFR-07: Extensibility
The system shall support adding new conversation source parsers without modifying core pipeline logic. The system shall support swapping the vector database backend (sqlite-vec → Qdrant) via configuration change.

---

## Success Metrics

| Metric | Target | Measurement Method |
|--------|--------|-------------------|
| Fragment extraction quality | > 85% rated atomic and self-contained | Quarterly human audit of 100 random fragments |
| Retrieval precision@10 | > 0.82 | Monthly benchmark against 50 labeled queries |
| Retrieval recall@10 | > 0.65 | Monthly benchmark against 50 labeled queries |
| Synthesis citation coverage | > 90% of claims cited | Automated citation audit on all synthesis responses |
| Synthesis groundedness | > 95% responses contain no hallucinated claims | Quarterly human audit of 50 responses |
| Ingestion failure rate | < 2% of conversations | Automatic tracking in ingestion_runs table |
| Query latency P95 | < 5 seconds | Automatic tracking in agent_logs |
| User satisfaction | Subjective weekly review | Personal usage log |

---

## Constraints and Assumptions

### Constraints
- Must run on a standard developer laptop (M-series Mac or equivalent) without GPU requirements
- Must operate within Anthropic API rate limits for claude-sonnet-4 and claude-haiku-4
- Storage must fit within a standard SSD (target: < 5GB for 200k fragments)
- Primary user has sufficient Python environment for local deployment

### Assumptions
- The primary user exports conversations periodically (weekly or monthly), not in real-time
- The majority of conversation content is in English
- Claude.ai and ChatGPT are the primary source platforms for v1.0
- The user has an Anthropic API key with sufficient credits for ingestion operations
- Ollama is available locally for embedding generation
- Fragment quality is more important than ingestion speed — LLM-based extraction is preferred over fast heuristic chunking

---

## Out of Scope

The following are explicitly not in scope for v1.0:

- Multi-user support or authentication
- Cloud deployment or remote access
- Real-time conversation capture
- Integration with external knowledge bases
- Mobile applications
- Conversation platforms beyond Claude.ai and ChatGPT
- Automatic relationship suggestion to the user (relationships are stored in the graph, not surfaced for manual curation in v1.0)
- Conversation annotation or manual fragment editing UI
- Export to formats other than Obsidian markdown
- Billing, monetization, or SaaS features

---

## Validation Checklist

- [x] Executive summary present and accurately describes the system
- [x] Problem statement defines all five failure modes of current AI conversation storage
- [x] Goals section clearly distinguishes goals from non-goals
- [x] At least one user persona defined with background, frustrations, needs, and technical context
- [x] User stories cover ingestion, retrieval, synthesis, graph exploration, and insight generation
- [x] All functional requirements numbered (FR-XX) and testable
- [x] All non-functional requirements numbered (NFR-XX) with measurable targets
- [x] Success metrics include target values and measurement methods
- [x] Constraints section distinguishes hardware, API, and assumption constraints
- [x] Out of scope section is specific (not generic)
- [x] FR-11 added for Async Capture Queue (Phase 7, deferred) (v1.1)
- [x] NFR-03 updated to include DataClass CLINICAL enforcement language (v1.1)
- [x] Non-Goals updated to clarify mobile capture deferral vs native app exclusion (v1.1)
