"""
tools/io/file_extractor.py — Extract conversation data from ZIP or JSON exports.
"""
from __future__ import annotations

import json
import logging
import zipfile
from pathlib import Path
from typing import Union

logger = logging.getLogger(__name__)


def extract_export(path: str) -> Union[dict, list]:
    """
    Read a conversation export file.

    Handles:
    - ZIP archives (extracts conversations.json)
    - Raw .json files
    - Directory of .json files (returns list of parsed dicts)

    Returns parsed JSON content (dict or list).
    Raises ValueError for unsupported formats.
    """
    p = Path(path)

    if not p.exists():
        raise FileNotFoundError(f"Export file not found: {path}")

    if p.is_dir():
        results = []
        for json_file in sorted(p.glob("*.json")):
            try:
                results.append(json.loads(json_file.read_text(encoding="utf-8")))
            except Exception as e:
                logger.warning("Skipping %s: %s", json_file.name, e)
        return results

    if p.suffix.lower() == ".zip":
        return _extract_zip(p)

    if p.suffix.lower() == ".json":
        return json.loads(p.read_text(encoding="utf-8"))

    raise ValueError(f"Unsupported export format: {p.suffix}. Expected .zip or .json")


def _extract_zip(path: Path) -> Union[dict, list]:
    """Extract conversations.json from a ZIP archive."""
    with zipfile.ZipFile(path, "r") as zf:
        names = zf.namelist()

        # Prefer conversations.json at any depth
        candidates = [n for n in names if n.endswith("conversations.json")]
        if not candidates:
            raise ValueError(
                f"No conversations.json found in {path.name}. "
                f"Available files: {names[:10]}"
            )

        # Use the shortest path (closest to root)
        target = sorted(candidates, key=len)[0]
        with zf.open(target) as f:
            return json.loads(f.read().decode("utf-8"))
