"""Display helpers for text the model wrote. The App shows it as escaped plain text only (st.text / st.code):
never Markdown, never HTML, never a clickable link, never an image. This module is the one place that prepares it."""
from __future__ import annotations

import json
import re

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f\u200b-\u200f\u202a-\u202e\u2066-\u2069\ufeff]")
_SCHEME = re.compile(r"(?i)\b(https?|ftp|file|javascript|data)(:)(//|[a-z])")


def safe_text(value) -> str:
    """Plain text for display: control and bidi-override characters removed, URL schemes defanged
    ('https://x' becomes 'https[:]//x') so nothing can be copied and opened by reflex."""
    s = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False, indent=1)
    return _SCHEME.sub(lambda m: f"{m.group(1)}[:]{m.group(3)}", _CTRL.sub("", s))


def draft_fields(draft_json: str | None) -> list[tuple[str, str]]:
    """Every field of the stored draft, in stored order, as (name, safe text). Unparseable drafts are shown raw."""
    try:
        d = json.loads(draft_json or "")
    except (TypeError, ValueError):
        return [("draft_json (not valid JSON, shown raw)", safe_text(draft_json or ""))]
    if not isinstance(d, dict):
        return [("draft_json", safe_text(d))]
    return [(safe_text(k), safe_text(v)) for k, v in d.items()]
