"""The formats of the normalized value of an entity, and whether a value follows one of them.

A format describes how the value is written: `YYYY-MM-DD` for a date, `DDDDDDD` for a number of seven digits.
  - a date: `YYYY` `YY` `MM` `DD` `HH` `mm` `ss` stand for their digits;
  - the other types: `D` is a digit, `A` a letter, `X` a letter or a digit, and a `+` after one of them means one or
    more of it;
  - anything else is literal.

The same syntax as the annotation space (`format.ts`): what the screen warns about, the server warns about."""

import re
from functools import lru_cache

_DATE_TOKENS = re.compile(r"YYYY|YY|MM|DD|HH|mm|ss")


@lru_cache(maxsize=256)
def format_to_regex(fmt: str, value_type: str = "text") -> re.Pattern[str]:
    out = ""
    i = 0
    while i < len(fmt):
        if value_type == "date":
            token = _DATE_TOKENS.match(fmt, i)
            if token:
                out += r"\d{4}" if token.group() == "YYYY" else r"\d{2}"
                i = token.end()
                continue
        elif fmt[i] in "DAX":
            out += r"\d" if fmt[i] == "D" else "[A-Za-z]" if fmt[i] == "A" else "[A-Za-z0-9]"
            if fmt[i + 1 : i + 2] == "+":
                out += "+"
                i += 1
            i += 1
            continue
        out += re.escape(fmt[i])
        i += 1
    return re.compile(f"^{out}$")


def matches(value: str, formats: list[str], value_type: str = "text") -> bool:
    """True when the value follows at least one of the formats (or when there is none to follow)."""
    return not formats or any(format_to_regex(fmt, value_type).match(value.strip()) for fmt in formats)
