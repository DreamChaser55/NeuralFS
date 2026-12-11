import re
from typing import Annotated, List, Optional, Union

from pydantic import AfterValidator

MAX_FSO_FILENAME_LENGTH = 30

def find_non_ascii_characters(value: Union[str, bytes]) -> Optional[str]:
    """Report up to five non-ASCII values and count any remaining ones."""
    if value.isascii():
        return None

    sample: List[str] = []
    count = 0
    for index, item in enumerate(value):
        byte = isinstance(item, int)
        code = item if byte else ord(item)
        if code < 128:
            continue
        count += 1
        if len(sample) < 5:
            if byte:
                sample.append(f"0x{code:02X} (byte offset {index})")
            else:
                sample.append(f"{item!r} (U+{code:04X}, index {index})")
    if count > len(sample):
        sample.append(f"... (+{count - len(sample)} more)")
    return ", ".join(sample)

def _ascii_check(v: str) -> str:
    """AfterValidator: raises ValueError if *v* contains any non-ASCII character."""
    offenders_details = find_non_ascii_characters(v)
    if offenders_details:
        raise ValueError(f"contains non-ASCII character(s): {offenders_details}")
    return v

# AsciiStr: a Pydantic Annotated type that enforces ASCII-only strings.
# Applied to FSO-facing string fields so validity is guaranteed at construction time.
AsciiStr = Annotated[str, AfterValidator(_ascii_check)]


def validate_fso_text(value: str) -> str:
    """Allow layout whitespace while rejecting control characters in FSO text."""
    control = re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", value)
    if control:
        raise ValueError(
            f"contains an unsupported ASCII control character (0x{ord(control[0]):02X}, offset {control.start()})"
        )
    return value


def validate_fso_identifier(value: str) -> str:
    """Validate a name or other token emitted on a single line."""
    if re.search(r"[\x00-\x1f\x7f]", value):
        raise ValueError("must not contain ASCII control characters or line breaks")
    if '"' in value:
        raise ValueError("must not contain double quotes")
    if any(marker in value for marker in (";", "/*", "!*")):
        raise ValueError("must not contain FSO comment delimiters")
    return value


def validate_xstr_text(value: str) -> str:
    validate_fso_text(value)
    if '"' in value:
        raise ValueError("must not contain double quotes. Use $quote for displayed double quotes")
    if "$end_multi_text" in value.casefold():
        raise ValueError("must not contain the reserved $end_multi_text marker")
    return value


FsoIdentifier = Annotated[AsciiStr, AfterValidator(validate_fso_identifier)]
XstrText = Annotated[AsciiStr, AfterValidator(validate_xstr_text)]
