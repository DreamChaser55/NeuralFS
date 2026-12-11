import re
from typing import List, Optional

from common.validation_utils import validate_xstr_text


def flatten_fso_text(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n").replace("\n", " ").strip()


def format_xstr(text: Optional[str], *, multiline: bool = False) -> str:
    """Write an unlocalized XSTR using FSO's replacement for backslashes."""
    text = validate_xstr_text(text or "")
    text = text.replace("\r\n", "\n").replace("\r", "\n") if multiline else flatten_fso_text(text)
    escaped = text.replace("\\", "$backslash")
    return f'XSTR("{escaped}", -1)'



_FSO_PUNCTUATION = {
    "$quote": '"',
    "$semicolon": ";",
    "$slash": "/",
    "$backslash": "\\",
}
_SPOKEN_PLACEHOLDERS = {**_FSO_PUNCTUATION, "$callsign": "Pilot", "$rank": "Lieutenant", "$rtitle": "Lieutenant"}


def render_fso_punctuation(text: str) -> str:
    """Apply the localization substitutions independent of the pilot profile."""
    for token, punctuation in _FSO_PUNCTUATION.items():
        text = text.replace(token, punctuation)
    return text


_COLOR_LETTERS = "WwKkBbGgYyEeVvRrPpOoFfHhNn"
_COLOR_OPEN = rf"\$[{_COLOR_LETTERS}]\{{"
_COLOR_TOKEN = rf"{_COLOR_OPEN}|\$[{_COLOR_LETTERS}](?=\s|$)"
_COLOR_CLOSE = r"\$\}"
_COLOR_SPAN_TAG_RE = re.compile(f"{_COLOR_OPEN}|{_COLOR_CLOSE}")
_COLOR_STYLE_TAG_RE = re.compile(_COLOR_TOKEN)
_STYLE_TAG_RE = re.compile("|".join((_COLOR_TOKEN, _COLOR_CLOSE, r"\$\|", *map(re.escape, _SPOKEN_PLACEHOLDERS))))
_MAX_COLOR_SPANS = 9

# FSO displays space before $} and consumes whitespace after it.
_PADDED_SPAN_PUNCTUATION_RE = re.compile(r"\s\$\}\s*('s\b|\.(?!\.)|[,;:!?)\]]|\$semicolon)", re.IGNORECASE)


def has_color_styling_tag(text: Optional[str]) -> bool:
    """Return whether text contains a span-opening or single-word color tag."""
    return bool(text and _COLOR_STYLE_TAG_RE.search(text))


def strip_text_styling_tags(text: Optional[str]) -> str:
    """Remove color tags and expand localization placeholders for speech."""
    if not text:
        return ""
    clean = _STYLE_TAG_RE.sub(lambda match: _SPOKEN_PLACEHOLDERS.get(match[0], ""), text)
    return re.sub(r"\s+", " ", clean).strip()


def extract_briefing_style_tags(text: Optional[str]) -> List[str]:
    """Return the recognized color tags and localization placeholders."""
    return sorted(set(_STYLE_TAG_RE.findall(text or "")))


def validate_span_style_tags(text: Optional[str]) -> List[str]:
    """Check balanced color spans and spaces before attached punctuation."""
    if not text:
        return []

    warnings = []
    stack = []
    for token in _COLOR_SPAN_TAG_RE.finditer(text):
        tag = token[0]
        if tag != "$}":
            if len(stack) == _MAX_COLOR_SPANS:
                warnings.append(f"Use at most {_MAX_COLOR_SPANS} nested color spans in FreeSpace Open.")
            stack.append(tag)
            continue

        if not stack:
            warnings.append("found '$}' with no matching opening span tag. Remove the extra '$}'.")
            continue

        stack.pop()
        punctuation = _PADDED_SPAN_PUNCTUATION_RE.match(text, token.start() - 1)
        if punctuation:
            displayed = render_fso_punctuation(punctuation[1])
            warnings.append(f"Remove whitespace before '$}}' to attach {displayed!r} to the colored text.")

    for open_tag in stack:
        warnings.append(f"span-style color tag '{open_tag}' is unclosed before end of text. Add '$}}' to close the span.")
    return warnings
