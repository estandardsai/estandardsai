import re

_LIST_SPLIT_PATTERN = re.compile(r"\n+|;\s*|\d+\.\s+")


def _clean_item(item) -> str:
    return str(item).strip()


def split_text_to_list(text: str) -> list[str]:
    """Split prose into list items using newlines, semicolons, or numbered lists only."""
    text = text.strip()
    if not text:
        return []
    parts = _LIST_SPLIT_PATTERN.split(text)
    return [part.strip() for part in parts if part.strip()]


def normalize_to_list(value) -> list[str]:
    """Coerce LLM output to a list of strings without character-level splitting."""
    if value is None:
        return []
    if isinstance(value, list):
        return [_clean_item(item) for item in value if _clean_item(item)]
    if isinstance(value, str):
        return split_text_to_list(value)
    cleaned = _clean_item(value)
    return [cleaned] if cleaned else []


def normalize_to_string(value) -> str:
    """Coerce LLM output to a single string for paragraph fields."""
    if value is None:
        return ""
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        items = [_clean_item(item) for item in value if _clean_item(item)]
        return " ".join(items)
    return _clean_item(value)
