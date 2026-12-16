"""Validation helpers for LLM-generated MDX articles."""

import re
import unicodedata


_METADATA_EXPORT = re.compile(r"^export const metadata[ \t]*=", re.MULTILINE)
_METADATA_END = re.compile(r"^};[ \t]*$", re.MULTILINE)
_METADATA_KEY = re.compile(r"^[A-Za-z_$][A-Za-z0-9_$]*$")
_METADATA_FIELD = re.compile(r"^[ \t]*([A-Za-z_$][A-Za-z0-9_$]*)[ \t]*:[ \t]*(.*?)[ \t]*,?[ \t]*$", re.MULTILINE)
_REQUIRED_METADATA_FIELDS = ("title", "description", "category", "date")
_DATE_VALUE = re.compile(r"^\d{4}-\d{2}-\d{2}$")


def normalize_table_markup(content: str) -> str:
    """Keep HTML line breaks and numeric comparisons readable in MDX tables."""
    lines = content.splitlines(keepends=True)
    fence = None
    for index, line in enumerate(lines):
        marker = re.match(r"^ {0,3}(`{3,}|~{3,})", line)
        if marker:
            if fence is None:
                fence = marker[1]
            elif marker[1].startswith(fence) and not line[marker.end():].strip():
                fence = None
            continue
        if fence or not line.lstrip().startswith("|"):
            continue
        parts = re.split(r"(`+[^`]*`+)", line)
        for i in range(0, len(parts), 2):
            text = re.sub(r"(?<!\\)<br\s*>", "<br />", parts[i], flags=re.I)
            parts[i] = re.sub(r"(?<!\\)<(?=[0-9])", "&lt;", text)
        lines[index] = "".join(parts)
    return "".join(lines)


def _metadata_fields(metadata_block: str) -> tuple[dict[str, str] | None, str]:
    """Return metadata fields only when every key uses an ASCII JavaScript identifier."""
    fields = {}
    for line in metadata_block.splitlines():
        stripped = line.strip()
        if not stripped or stripped == "{":
            continue
        if ":" not in stripped:
            return None, f"Invalid metadata line: {stripped}"

        original_key = stripped.split(":", 1)[0].strip()
        raw_key = original_key
        # Models occasionally add a combining accent to an otherwise ASCII
        # metadata key (for example ``descriptión``).  Strip combining marks
        # only; non-ASCII letters and homoglyphs still fail the ASCII check.
        raw_key = "".join(
            char for char in unicodedata.normalize("NFKD", raw_key) if not unicodedata.combining(char)
        )
        if not _METADATA_KEY.fullmatch(raw_key):
            return None, f"Metadata key must be an ASCII identifier: {raw_key}"

        normalized_line = line.replace(original_key, raw_key, 1)
        match = _METADATA_FIELD.fullmatch(normalized_line)
        if match is None:
            return None, f"Invalid metadata field: {raw_key}"
        fields[match.group(1)] = match.group(2).rstrip(",").strip()

    return fields, ""


def _required_string(value: str | None) -> bool:
    if value is None or len(value) < 2 or value[0] not in ('"', "'") or value[-1] != value[0]:
        return False
    return bool(value[1:-1].strip())


def validate_mdx_article(content: str, minimum_length: int) -> tuple[bool, str]:
    """Validate the MDX shape required for generated and translated articles."""
    if not content or not content.strip():
        return False, "Empty content"

    normalized = content.lstrip("\ufeff \t\r\n")
    first_export = _METADATA_EXPORT.search(normalized)
    if first_export is None or first_export.start() != 0:
        return False, "MDX must start with an export const metadata block"

    metadata_count = len(_METADATA_EXPORT.findall(normalized))
    if metadata_count != 1:
        return False, f"Expected exactly one metadata export, found {metadata_count}"

    metadata_end = _METADATA_END.search(normalized, first_export.end())
    if metadata_end is None:
        return False, "Metadata export is missing its closing };"

    fields, metadata_error = _metadata_fields(normalized[first_export.end():metadata_end.start()])
    if metadata_error:
        return False, metadata_error

    for field in _REQUIRED_METADATA_FIELDS:
        if not _required_string(fields.get(field)):
            return False, f"Metadata requires a non-empty string field: {field}"

    date_value = fields["date"][1:-1]
    if not _DATE_VALUE.fullmatch(date_value):
        return False, "Metadata date must use YYYY-MM-DD"

    body = normalized[metadata_end.end():].strip()
    if not body:
        return False, "Article body is missing after metadata export"
    if re.search(r"""\bsrc\s*=\s*["']image_agent_tag_""", body, re.I):
        return False, "Unresolved image_agent_tag placeholder: remove the image element"

    if len(normalized) < minimum_length:
        return False, f"Content too short ({len(normalized)} chars)"

    return True, ""
