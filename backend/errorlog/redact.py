"""
What may be kept of a request: secrets are replaced before anything is stored.
"""

import json
import re
from typing import Any

MASK = "[hidden]"
# Names (parts of them) whose values are never kept.
SECRET = re.compile(
    r"pass|secret|token|code|key|otp|mfa|auth|credential|iban|session|cookie"
    r"|signature|captcha|challenge|csrf|bearer",
    re.IGNORECASE,
)
MAX_TEXT = 1000
MAX_ITEMS = 100
MAX_DEPTH = 8
MAX_JSON = 20_000


def is_secret(name: object) -> bool:
    """Tell whether the value under a name must not be kept."""
    return bool(SECRET.search(str(name)))


def redact(value: Any, depth: int = 0) -> Any:
    """Copy a value of a request without its secrets and with a bounded size.

    Args:
        value: Parsed JSON or form data.
        depth: How deep the value is nested already.

    Returns:
        The value, with secrets masked and long texts and lists cut.
    """
    if depth >= MAX_DEPTH:
        return "[too deep]"
    if isinstance(value, dict):
        return {
            str(k): MASK if is_secret(k) else redact(v, depth + 1)
            for k, v in list(value.items())[:MAX_ITEMS]
        }
    if isinstance(value, list | tuple):
        return [redact(v, depth + 1) for v in value[:MAX_ITEMS]]
    if isinstance(value, str) and len(value) > MAX_TEXT:
        return value[:MAX_TEXT] + "…"
    return value


def bounded(value: Any) -> Any:
    """Keep a redacted value only if it is small enough when written as JSON."""
    text = json.dumps(value, default=str)
    if len(text) <= MAX_JSON:
        return value
    return {"_truncated": text[:MAX_JSON] + "…"}
