"""
interfaces/obsidian_sync/exporter.py — Export EnrichedFragments to Obsidian-compatible markdown.

Features:
- YAML frontmatter with all fragment metadata
- Fragment content as markdown body
- CLINICAL fragments excluded by default (configurable)
- Filename derived from fragment_id and summary slug
- Idempotent: overwrites if fragment content has changed
"""
from __future__ import annotations

import logging
import re
import sqlite3
from pathlib import Path

from core.models import DataClass, EnrichedFragment

logger = logging.getLogger(__name__)

# Data classes excluded from export by default
_DEFAULT_EXCLUDE_CLASSES = {DataClass.CLINICAL}


def export_fragment(
    fragment: EnrichedFragment,
    vault_path: Path,
    exclude_classes: set[DataClass] | None = None,
    subfolder: str = "Knowledge Fragments",
) -> Path | None:
    """
    Export a single EnrichedFragment to an Obsidian markdown file.

    Args:
        fragment: The fragment to export.
        vault_path: Root path of the Obsidian vault.
        exclude_classes: DataClass values to skip (default: {CLINICAL}).
        subfolder: Subdirectory within the vault.

    Returns:
        Path to the written file, or None if skipped.
    """
    if exclude_classes is None:
        exclude_classes = _DEFAULT_EXCLUDE_CLASSES

    if fragment.data_class in exclude_classes:
        logger.debug(
            "Skipping fragment %s (data_class=%s)",
            fragment.fragment_id,
            fragment.data_class.value,
        )
        return None

    output_dir = vault_path / subfolder / _domain_slug(fragment)
    output_dir.mkdir(parents=True, exist_ok=True)

    filename = _build_filename(fragment)
    file_path = output_dir / filename

    content = _render_markdown(fragment)
    file_path.write_text(content, encoding="utf-8")
    logger.debug("Exported fragment %s → %s", fragment.fragment_id, file_path)
    return file_path


def export_all(
    db_path: str,
    vault_path: str | Path,
    exclude_classes: set[DataClass] | None = None,
    limit: int = 0,
) -> dict:
    """
    Export all non-deleted fragments from the database to an Obsidian vault.

    Args:
        db_path: Path to the SQLite database.
        vault_path: Destination Obsidian vault directory.
        exclude_classes: DataClass values to skip.
        limit: Max fragments to export (0 = all).

    Returns:
        dict with exported/skipped/failed counts.
    """
    from tools.storage.fragment_hydrator import hydrate_fragments

    vault_path = Path(vault_path)
    if exclude_classes is None:
        exclude_classes = _DEFAULT_EXCLUDE_CLASSES

    with sqlite3.connect(db_path) as conn:
        query = "SELECT fragment_id FROM fragments WHERE is_deleted=0"
        if limit > 0:
            query += f" LIMIT {limit}"
        rows = conn.execute(query).fetchall()
        fragment_ids = [r[0] for r in rows]
        fragments = hydrate_fragments(fragment_ids, conn)

    exported = 0
    skipped = 0
    failed = 0

    for fragment in fragments:
        try:
            result = export_fragment(fragment, vault_path, exclude_classes)
            if result is None:
                skipped += 1
            else:
                exported += 1
        except Exception as e:
            logger.warning("Failed to export fragment %s: %s", fragment.fragment_id, e)
            failed += 1

    logger.info(
        "Obsidian export complete: %d exported, %d skipped, %d failed",
        exported, skipped, failed,
    )
    return {"exported": exported, "skipped": skipped, "failed": failed}


# ─── Helpers ──────────────────────────────────────────────────────────────────

def _render_markdown(fragment: EnrichedFragment) -> str:
    """Render a fragment as Obsidian-compatible markdown with YAML frontmatter."""
    domain_str = ", ".join(fragment.domain) if fragment.domain else ""
    project_str = ", ".join(fragment.project) if fragment.project else ""
    tags_str = ", ".join(f"#{t}" for t in fragment.tags) if fragment.tags else ""
    occurred = fragment.occurred_at.strftime("%Y-%m-%d") if fragment.occurred_at else ""
    created = fragment.created_at.strftime("%Y-%m-%dT%H:%M:%S") if fragment.created_at else ""

    # Build YAML frontmatter
    frontmatter = (
        "---\n"
        f"fragment_id: {fragment.fragment_id}\n"
        f"type: {fragment.fragment_type.value}\n"
        f"data_class: {fragment.data_class.value}\n"
        f"domain: [{domain_str}]\n"
        f"project: [{project_str}]\n"
        f"tags: [{', '.join(fragment.tags or [])}]\n"
        f"conversation: {fragment.conversation_id}\n"
        f"block: {fragment.block_id}\n"
        f"occurred_at: {occurred}\n"
        f"created_at: {created}\n"
        f"confidence: {fragment.extraction_confidence:.2f}\n"
        f"schema_version: {fragment.schema_version}\n"
        "---\n"
    )

    # Body
    body = (
        f"# {fragment.summary}\n\n"
        f"{fragment.content}\n"
    )

    # Tag footer
    if tags_str:
        body += f"\n{tags_str}\n"

    return frontmatter + "\n" + body


def _domain_slug(fragment: EnrichedFragment) -> str:
    """Get the primary domain as a safe directory name."""
    if not fragment.domain:
        return "Uncategorised"
    return _safe_name(fragment.domain[0])


def _build_filename(fragment: EnrichedFragment) -> str:
    """Build a filename: KF_<id_prefix>_<summary_slug>.md"""
    id_part = fragment.fragment_id[:16]
    summary_slug = _safe_name(fragment.summary)[:60]
    return f"{id_part}_{summary_slug}.md"


def _safe_name(text: str) -> str:
    """Convert arbitrary text to a safe filesystem name."""
    text = text.strip()
    text = re.sub(r"[^\w\s-]", "", text)
    text = re.sub(r"\s+", "_", text)
    return text[:80]
