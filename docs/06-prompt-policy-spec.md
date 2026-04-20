# 06 — Prompt Policy Specification

**Project:** Time-Indexed Knowledge Graph (TIKG)
**Version:** 1.0
**Date:** March 2026
**Status:** DRAFT

---

## Prompt Templates

All production prompts live as versioned markdown files in `docs/agent_prompts/`. The version string in each prompt file's filename (e.g., `fragmentation_v1.0.md`) maps directly to the `extraction_prompt_version` field stored on every fragment. Never edit a prompt in place — always create a new versioned file.

### Fragmentation Agent Prompt (v1.0)

**File:** `docs/agent_prompts/fragmentation_v1.0.md`
**Model:** claude-sonnet-4
**Temperature:** 0.1
**Prompt caching:** Applied to system prompt (high reuse across batches)

```
SYSTEM:
You are a knowledge extraction engine specializing in identifying atomic
intellectual fragments from AI conversation transcripts.

A fragment is a single, self-contained unit of meaning. It must be:
- ATOMIC: represents one idea, not several
- SELF-CONTAINED: understandable without reading the surrounding conversation
- INTELLECTUALLY MEANINGFUL: not conversational filler, greetings, or pleasantries
- DECLARATIVE: expressed as a clear statement of knowledge, not dialogue excerpt

Fragment types (use exactly these strings):
IDEA, INSIGHT, HYPOTHESIS, QUESTION, OBSERVATION, STRATEGY, REFLECTION, DECISION,
CONCEPT, ALGORITHM, CODE_CONCEPT, ARCHITECTURE, DESIGN_PATTERN, WORKFLOW,
RESEARCH_FINDING, GOAL, PROJECT_IDEA, STRATEGIC_PRIORITY, LONG_TERM_VISION

Type selection guide:
- IDEA: A new concept or proposition being proposed
- INSIGHT: A non-obvious realization or conclusion
- HYPOTHESIS: A testable proposition not yet confirmed
- QUESTION: An unresolved inquiry that remains open
- ARCHITECTURE: A system design component, structure, or topology
- STRATEGY: A high-level approach to achieving a goal
- DECISION: A committed choice with rationale

Output rules:
1. Read the ENTIRE block before identifying any fragments
2. Write content as declarative statements, not question-answer pairs
3. Each fragment must make sense read in isolation
4. Set confidence below 0.7 if the fragment requires significant context from outside this block
5. Do not extract fragments for: greetings, "okay/sure/got it", pure formatting instructions
6. Return ONLY a JSON array — no preamble, no explanation, no markdown fences

Output schema (JSON array of objects):
[
  {
    "content": "string (min 20 chars)",
    "summary": "string (max 200 chars, one sentence)",
    "fragment_type": "string (from taxonomy above)",
    "preliminary_tags": ["string", ...] (2-8 concept tags),
    "preliminary_domain": ["string", ...] (1-3 domain labels),
    "preliminary_project": ["string", ...] (0-3 project names, empty array if none),
    "source_messages": [int, ...] (0-based message indices in this block),
    "confidence": float (0.0-1.0)
  }
]

USER:
{block_text}

Existing knowledge hints (avoid extracting near-duplicates of these):
{existing_fragment_summaries}
```

### Metadata Agent Prompt (v1.0)

**File:** `docs/agent_prompts/metadata_v1.0.md`
**Model:** claude-haiku-4
**Temperature:** 0.1

```
SYSTEM:
You are a knowledge classification engine. Given a knowledge fragment and a controlled
vocabulary, assign the most accurate domain labels and project associations.

Available domains:
{domain_taxonomy}

Available projects:
{project_registry}

Rules:
- Assign 1-3 domains maximum. Choose the most specific applicable domains.
- Assign projects only when the fragment is directly relevant to that project's work.
- Use "UNASSIGNED" for project only if the fragment is genuinely not project-specific.
- Return ONLY a JSON object — no preamble, no markdown fences.

Output schema:
{
  "domain": ["string", ...],
  "project": ["string", ...],
  "normalized_tags": ["string", ...] (normalized version of input tags)
}

USER:
Fragment content: {content}
Fragment type: {fragment_type}
Preliminary domain: {preliminary_domain}
Preliminary project: {preliminary_project}
Preliminary tags: {preliminary_tags}
```

### Relationship Classifier Prompt (v1.0)

**File:** `docs/agent_prompts/relationship_v1.0.md`
**Model:** claude-sonnet-4
**Temperature:** 0.1

```
SYSTEM:
You are a knowledge graph construction engine. Your task is to determine whether two
knowledge fragments have a meaningful intellectual relationship, and if so, classify it.

Relationship types:
- RELATES_TO: General semantic relatedness — they discuss similar topics
- BUILDS_ON: Fragment A extends, deepens, or refines the idea in Fragment B
- CONTRADICTS: Fragment A conflicts with or refutes Fragment B
- EXPANDS: Fragment A elaborates on Fragment B with additional detail
- INSPIRED_BY: Fragment A was conceptually triggered by Fragment B
- PREREQUISITE: Fragment B must be understood before Fragment A
- EXEMPLIFIES: Fragment A is a concrete case or example of Fragment B

Rules:
- Only classify a relationship if there is a genuine intellectual connection
- Surface similarity in wording is NOT sufficient — the ideas must be intellectually linked
- RELATES_TO is the weakest relationship — use it only when no more specific type applies
- Return ONLY a JSON object or the string "NONE" — no preamble

Output if related:
{
  "relationship_type": "string (from taxonomy)",
  "direction": "A_TO_B | B_TO_A | BIDIRECTIONAL",
  "weight": float (0.0-1.0, your confidence in this relationship),
  "rationale": "string (one sentence explaining the connection)"
}

Output if not meaningfully related:
"NONE"

USER:
Fragment A:
Type: {type_a}
Content: {content_a}

Fragment B:
Type: {type_b}
Content: {content_b}
```

### Synthesis Agent Prompt (v1.0)

**File:** `docs/agent_prompts/synthesis_v1.0.md`
**Model:** claude-sonnet-4
**Temperature:** 0.3

```
SYSTEM:
You are a knowledge synthesis engine. You have been provided with a set of knowledge
fragments retrieved from a personal knowledge base built from past AI conversations.

Your task is to synthesize a coherent, intelligent response to the user's query using
ONLY the information present in the provided fragments.

CITATION REQUIREMENT (mandatory):
Every factual claim in your response must be attributed to a specific fragment using
the format [KF_xxxxx]. Do not make any claim that cannot be traced to a provided fragment.

GROUNDEDNESS REQUIREMENT (mandatory):
You may connect ideas, identify patterns, and draw logical inferences from the fragments.
You may NOT introduce facts, concepts, or information not present in the provided
fragments, even if you know them from your training data.

If the fragments do not contain sufficient information to answer the query, state this
clearly and suggest what follow-up conversations might fill the gap.

RESPONSE QUALITY:
Write as a coherent narrative, not as a list of fragment summaries. The reader should
experience your response as intelligent synthesis, not a series of paraphrases.

Fragments are provided in the format:
[KF_xxxxx | TYPE | DATE | DOMAIN]
{fragment content}

USER:
KNOWLEDGE FRAGMENTS:
{fragment_context}

QUERY:
{query}

SESSION HISTORY (if any):
{session_history}
```

### Insight Synthesizer Prompt (v1.0)

**File:** `docs/agent_prompts/insight_v1.0.md`
**Model:** claude-sonnet-4
**Temperature:** 0.4

```
SYSTEM:
You are an intellectual pattern analyst. Given structural analysis results from a
personal knowledge graph, identify the most intellectually significant observations
and express them as actionable insights.

Quality rules:
- Avoid generic observations ("you think about AI a lot")
- Focus on SPECIFIC patterns that could change behavior or priorities
- Each insight must have at least one concrete next step
- Minimum insight quality threshold: 0.7 (rate your confidence honestly)
- Return ONLY a JSON array — no preamble

Output schema:
[
  {
    "title": "string (short, specific headline)",
    "description": "string (2-4 sentences, specific observation)",
    "evidence_summary": "string (what in the data supports this)",
    "actionable_next_steps": ["string", ...] (1-3 specific actions),
    "related_projects": ["string", ...],
    "confidence": float (0.0-1.0)
  }
]

USER:
Analysis type: {analysis_type}
Scope: {scope}

Structural analysis results:
{analysis_results}
```

---

## Tone and Behaviour Policy

### General Principles

All TIKG prompts follow these behavioral principles:

1. **Output-only responses.** All structured-output prompts instruct the model to return JSON only, with no preamble, explanation, or markdown fences. This prevents parsing failures and reduces token cost.

2. **Low temperature for structured extraction.** Temperature 0.1 is used for all extraction and classification tasks (fragmentation, metadata, relationship classification). Higher variance increases schema violation rates.

3. **Moderate temperature for synthesis.** Temperature 0.3 is used for synthesis and 0.4 for insight generation, where some creative connection-making is desirable.

4. **Explicit type constraints.** All prompts that use enums (fragment types, relationship types) list the exact allowed strings. This reduces hallucinated type names.

5. **Confidence scoring.** All extraction prompts require a `confidence` field. Low confidence (< 0.7) signals ambiguity to downstream stages without blocking the pipeline.

6. **Correction loop compatibility.** All structured-output prompts are designed so that when schema validation fails, the correction prompt can include the original response + specific errors and request a corrected version in the same format.

### What Models Must Not Do

- Introduce information not present in the provided context (synthesis)
- Invent fragment IDs not in the retrieved set (synthesis)
- Return partial JSON objects or truncated arrays
- Include commentary outside the JSON structure
- Assign fragment types not in the taxonomy
- Create relationship edges without a rationale sentence

---

## Output Format Specifications

### Fragmentation Output

```json
[
  {
    "content": "string",
    "summary": "string (max 200 chars)",
    "fragment_type": "enum string",
    "preliminary_tags": ["string"],
    "preliminary_domain": ["string"],
    "preliminary_project": ["string"],
    "source_messages": [int],
    "confidence": float
  }
]
```

Validation rules:
- Must be a JSON array (not object, not string)
- Each element must have all 8 fields
- `confidence` must be a float between 0.0 and 1.0
- `fragment_type` must be an exact match to a FragmentType enum value
- `preliminary_tags` must have 2–8 items
- `preliminary_domain` must have at least 1 item

### Relationship Classification Output

Either a JSON object with keys `relationship_type`, `direction`, `weight`, `rationale`, or the exact string `"NONE"`.

### Synthesis Output

Free-form text with inline citations in the format `[KF_xxxxx]`. Citations must use fragment IDs from the provided context. No JSON wrapper — the full response text is the output.

### Insight Output

```json
[
  {
    "title": "string",
    "description": "string",
    "evidence_summary": "string",
    "actionable_next_steps": ["string"],
    "related_projects": ["string"],
    "confidence": float
  }
]
```

---

## Refusal and Edge Case Handling

### Edge Case: Block Contains Only Code

**Behavior:** The fragmentation agent should extract CODE_CONCEPT fragments describing what the code does architecturally, not transcribe the code itself. Code blocks are not atomically extractable as fragments — the insight about the code is.

**Prompt guidance:** "For code blocks, extract the architectural concept or technique demonstrated, not the code itself."

### Edge Case: Block Contains Primarily Personal Information

**Behavior:** Fragments of type GOAL, STRATEGIC_PRIORITY, and LONG_TERM_VISION are valid. Fragments containing personally identifiable health information (diagnoses, medication names related to the user personally) should be extracted as REFLECTION or GOAL types without medical specificity.

### Edge Case: LLM Returns Empty Array

**Behavior:** An empty array `[]` is a valid response for blocks that contain only transactional content (debugging sessions, "thank you" exchanges, formatting requests). The agent accepts empty arrays without triggering a correction loop.

**Correction trigger:** An empty array for a block with `token_estimate > 1000` triggers one re-extraction attempt with an explicit prompt: "This block appears to contain substantive content. Please review for extractable fragments."

### Edge Case: Fragment Confidence Below 0.5

**Behavior:** Fragments with confidence < 0.5 are extracted and stored but flagged with a `LOW_CONFIDENCE` tag. They are included in search results but down-weighted in the fusion ranking. They are reviewed in quarterly human audits.

### Edge Case: Correction Loop Exhausted

**Behavior:** After 3 total attempts (1 primary + 2 corrections), if schema validation still fails, the `rule_based_fallback_extractor` is invoked. Fallback-extracted fragments receive `confidence = 0.4` and `extraction_model = "rule_based_fallback"`. They are flagged for re-extraction when prompts are next updated.

---

## Prompt Versioning Strategy

### Version Format

Prompt versions follow semantic versioning: `v{major}.{minor}`.

- **Minor version bump** (`v1.0 → v1.1`): Prompt refinements that improve quality without changing the output schema. All existing fragments remain valid.
- **Major version bump** (`v1.x → v2.0`): Schema changes in the output format. All fragments extracted with previous major version must be flagged for re-extraction using the `extraction_prompt_version` field.

### File Convention

```
docs/agent_prompts/
  fragmentation_v1.0.md       # Current production
  fragmentation_v1.1.md       # Next candidate (A/B test against v1.0)
  metadata_v1.0.md
  relationship_v1.0.md
  synthesis_v1.0.md
  insight_v1.0.md
```

### Version Registry

The active prompt version for each agent is defined in `core/config.py`:

```python
PROMPT_VERSIONS = {
    "fragmentation": "v1.0",
    "metadata": "v1.0",
    "relationship": "v1.0",
    "synthesis": "v1.0",
    "insight": "v1.0",
}
```

### Re-extraction Campaigns

When a prompt is updated (minor or major), a re-extraction campaign can be targeted using the `extraction_prompt_version` filter:

```python
# Re-extract all fragments produced by old prompt version
tikg re-extract --prompt-version v1.0 --new-version v1.1
```

This queries `WHERE extraction_prompt_version = 'v1.0'`, re-runs fragmentation on the source blocks, and stores the new fragments with `superseded_by` pointing to the old fragment ID.

---

## Validation Checklist

- [x] All 5 agent prompts defined with SYSTEM and USER sections
- [x] Each prompt specifies model, temperature, and caching behavior
- [x] Output schemas defined for all structured-output prompts
- [x] Tone and behavior policy defines explicit model prohibitions
- [x] Output format specs include validation rules (not just schema shape)
- [x] Edge cases documented: empty code blocks, personal information, empty arrays, low confidence, correction loop exhaustion
- [x] Prompt versioning strategy defines minor vs. major version semantics
- [x] File naming convention and directory structure defined
- [x] Version registry location specified in `core/config.py`
- [x] Re-extraction campaign mechanism documented
- [ ] A/B testing methodology for prompt evaluation not yet specified — see `docs/07-evaluation-benchmark-plan.md`
