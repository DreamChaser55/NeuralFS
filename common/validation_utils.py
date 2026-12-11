import re
from typing import Annotated, List, Optional, Union

from pydantic import AfterValidator

MAX_FSO_FILENAME_LENGTH = 30

def find_non_ascii_characters(value: Union[str, bytes]) -> Optional[str]:
    """
    Checks a string or byte array for non-ASCII characters (> 127).
    Returns a formatted string describing the offenders if any are found, or None if the value is purely ASCII.
    """
    if isinstance(value, str) and value.isascii():
        return None
        
    offenders: List[str] = []
    
    if isinstance(value, bytes):
        for index, byte_val in enumerate(value):
            if byte_val > 127:
                offenders.append(f"0x{byte_val:02X} (byte offset {index})")
    else:
        # value is narrowed to str here, but cast to satisfy type checkers
        for index, ch in enumerate(str(value)):
            if ord(ch) > 127:
                offenders.append(f"{repr(ch)} (U+{ord(ch):04X}, index {index})")
                
    if not offenders:
        return None
        
    if isinstance(value, bytes):
        return ", ".join(offenders)
    details = ", ".join(offenders[:5])
    if len(offenders) > 5:
        details += f", ... (+{len(offenders) - 5} more)"
        
    return details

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
    if re.search(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]", value):
        raise ValueError("must not contain ASCII control characters other than tabs and line breaks")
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
