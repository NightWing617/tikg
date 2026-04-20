"""
tools/nlp/schema_validator.py — Validate LLM JSON output against Pydantic models.
"""
from __future__ import annotations

import json
import logging
from typing import Type, TypeVar

from pydantic import BaseModel, ValidationError

from core.models import RawFragment

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)


def validate_fragment_json(
    raw_json: str,
) -> tuple[bool, list[RawFragment], list[str]]:
    """
    Parse and validate a JSON string expected to be a list of RawFragment objects.

    Returns:
        (is_valid, fragments, error_messages)
    """
    # Strip markdown code fences if present
    cleaned = raw_json.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        return False, [], [f"JSON parse error: {e}"]

    if not isinstance(data, list):
        return False, [], [f"Expected JSON array, got {type(data).__name__}"]

    fragments: list[RawFragment] = []
    errors: list[str] = []

    for i, item in enumerate(data):
        try:
            fragment = RawFragment.model_validate(item)
            fragments.append(fragment)
        except ValidationError as e:
            for err in e.errors():
                field = ".".join(str(loc) for loc in err["loc"])
                errors.append(f"Fragment[{i}].{field}: {err['msg']}")

    if errors:
        return False, [], errors

    return True, fragments, []


def validate_model(
    raw_json: str,
    model_class: Type[T],
) -> tuple[bool, T | None, list[str]]:
    """Generic validator for any Pydantic model."""
    cleaned = raw_json.strip()
    if cleaned.startswith("```"):
        lines = cleaned.split("\n")
        cleaned = "\n".join(lines[1:-1] if lines[-1].strip() == "```" else lines[1:])

    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError as e:
        return False, None, [f"JSON parse error: {e}"]

    try:
        obj = model_class.model_validate(data)
        return True, obj, []
    except ValidationError as e:
        errors = [
            f"{'.'.join(str(loc) for loc in err['loc'])}: {err['msg']}"
            for err in e.errors()
        ]
        return False, None, errors
