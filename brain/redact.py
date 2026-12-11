from __future__ import annotations

import re

SHARE = "<share-token>"
SECRET = "<redacted>"

# Share tokens show up as a query param, as a path segment after /shares/ and as a JSON name.
_QUERY = re.compile(r"(?i)(share_token=)[^&\s\"'<>]+")
_PATH = re.compile(r"(?i)(shares/)(?!<)[A-Za-z0-9_-]{4,}")
# Anything that looks like a credential in a JSON body: "accessToken":"...", "password":"..."
_JSON = re.compile(r'(?i)("[A-Za-z_]*(?:token|secret|password|passwd)[A-Za-z_]*"\s*:\s*)"[^"]*"')


def mask_with_count(text: str) -> tuple[str, int]:
    """Replace share tokens and credential-looking JSON values. Returns (text, replacements)."""
    n = 0

    def share(m: re.Match[str]) -> str:
        nonlocal n
        n += 1
        return m.group(1) + SHARE

    def secret(m: re.Match[str]) -> str:
        nonlocal n
        n += 1
        return m.group(1) + f'"{SECRET}"'

    text = _QUERY.sub(share, text)
    text = _PATH.sub(share, text)
    text = _JSON.sub(secret, text)
    return text, n


def mask(text: str) -> str:
    return mask_with_count(text)[0]
