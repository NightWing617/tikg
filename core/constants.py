"""core/constants.py — Controlled vocabularies, taxonomies, clinical patterns."""

DOMAIN_TAXONOMY = [
    "AI Engineering", "Software Architecture", "Machine Learning",
    "Clinical Medicine", "Medical Education", "Pharmacology",
    "Trading & Finance", "Algorithmic Trading", "Risk Management",
    "Cognitive Science", "Neuroscience", "Personal Development",
    "Business Strategy", "Product Management", "Marketing",
    "Automation", "DevOps", "Data Engineering",
    "Knowledge Management", "Research Methodology",
    "General Technology", "Other",
]

PROJECT_REGISTRY = [
    "Time-Indexed Knowledge Graph", "TIKG",
    "Horse Racing AI", "MediOS", "Khedun Digital",
    "Trading Bot", "Crypto Trading", "Neuroregeneration Protocol",
    "ICD Email System", "Discord Medical Platform",
    "Voice Pipeline", "n8n Automation",
]

# Patterns that trigger data_class=CLINICAL classification.
# Conservative: over-classify rather than under-classify.
CLINICAL_PATTERNS = [
    r"\b(mg|mcg|ug|mL|mmol|IU)\b",
    r"\b(diagnosis|differential|prognosis|aetiology|pathophysiology)\b",
    r"\b(GCS|SOFA|APACHE|qSOFA|NEWS|AVPU)\b",
    r"\b(antibiotic|antifungal|antiviral|analgesic|antipyretic)\b",
    r"\b(IV|IM|SC|PO|SL|PR)\b",
    r"\b(ECG|ABG|FBC|UEC|LFT|CXR|CT scan|MRI)\b",
    r"\b(sepsis|shock|trauma|resuscitation|intubation)\b",
    r"\b(HPCSA|GMC|AMC|clinical rotation|ward round|patient|case)\b",
    r"\b(intern|registrar|consultant|attending|ward|ICU|casualty|ED)\b",
    r"\btablet|capsule|ampoule|vial|infusion\b",
]

TAG_SYNONYMS = {
    "llm": "large_language_model",
    "ml": "machine_learning",
    "ai": "artificial_intelligence",
    "db": "database",
    "rag": "retrieval_augmented_generation",
    "vec": "vector",
    "kg": "knowledge_graph",
    "kb": "knowledge_base",
}

PROMPT_VERSIONS = {
    "fragmentation": "v1.0",
    "metadata": "v1.0",
    "relationship": "v1.0",
    "synthesis": "v1.0",
    "insight": "v1.0",
}

# RRF weighting by retrieval mode
RETRIEVAL_WEIGHTS = {
    "SEMANTIC":  {"vector": 0.5, "fts": 0.3, "graph": 0.2},
    "TEMPORAL":  {"vector": 0.3, "fts": 0.2, "graph": 0.1},
    "PROJECT":   {"vector": 0.4, "fts": 0.4, "graph": 0.2},
    "SYNTHESIS": {"vector": 0.3, "fts": 0.2, "graph": 0.5},
}

TEMPORAL_INDICATORS = [
    "in january", "in february", "in march", "in april", "in may", "in june",
    "in july", "in august", "in september", "in october", "in november", "in december",
    "last month", "last week", "last year", "in 2024", "in 2025", "in 2026",
    "when did i", "what did i think", "back in", "at the time",
]

PROJECT_INDICATORS = [
    "the project", "horse racing", "medios", "tikg", "trading bot",
    "khedun digital", "medios saas", "rag pipeline", "knowledge graph",
]

SYNTHESIS_INDICATORS = [
    "how has", "how did", "evolution", "changed over time",
    "compare", "difference between", "contrast", "versus",
]

LLM_COSTS_PER_1K = {
    # Anthropic cloud models
    "claude-sonnet-4-20250514":  {"input": 0.003,   "output": 0.015},
    "claude-haiku-4-5-20251001": {"input": 0.00025,  "output": 0.00125},
    # Ollama local models — zero API cost; tracked for token logging only
    "gemma4:e4b":    {"input": 0.0, "output": 0.0},
    "gemma4:e2b":    {"input": 0.0, "output": 0.0},
    "gemma4:26b":    {"input": 0.0, "output": 0.0},
    "gemma4:31b":    {"input": 0.0, "output": 0.0},
    "qwen2.5:1.5b":  {"input": 0.0, "output": 0.0},
}

# Concurrency limits per agent type
# Ollama processes one request at a time on a single GPU context — keep low
AGENT_CONFIG = {
    "fragmentation": {"max_concurrent": 2},
    "metadata":      {"max_concurrent": 2},
    "embedding":     {"max_concurrent": 8},
    "relationship":  {"max_concurrent": 2},
    "segmentation":  {"max_concurrent": 4},
}
