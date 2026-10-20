"""Text that people type: trimmed before its length is checked, and free of control characters.

``Line`` is one line (a name, an organisation); ``Prose`` may hold line breaks and tabs (notes, a
description). Both refuse NUL and the other control characters, which PostgreSQL cannot store in a
text column and which no person means to type. Trimming first means a value of only spaces fails
``min_length`` instead of being stored as a blank name.
"""

from __future__ import annotations

import re
from typing import Annotated, Any

from pydantic import AfterValidator, BeforeValidator

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")  # everything but \t \n \r
_BREAKS = re.compile(r"[\t\n\r]")


def _strip(value: Any) -> Any:
    return value.strip() if isinstance(value, str) else value


def _prose(value: str) -> str:
    if _CONTROL.search(value):
        raise ValueError("contains control characters")
    return value


def _line(value: str) -> str:
    _prose(value)
    if _BREAKS.search(value):
        raise ValueError("must be one line")
    return value


Line = Annotated[str, BeforeValidator(_strip), AfterValidator(_line)]
Prose = Annotated[str, BeforeValidator(_strip), AfterValidator(_prose)]
