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


def evidence_line(e: dict) -> str:
    """One evidence line: 'B26-0128: fact', 'SOP-QA-001 v3 §6.2: fact', 'DEV-2026-007 (all sections): fact'.
    Empty or placeholder version and section are left out."""
    def clean(x):
        x = "" if x is None else str(x).strip()
        return "" if x in ("-", "None", "null") else x
    doc, ver, sec, fact = (clean(e.get(k)) for k in ("doc_id", "version", "section", "fact"))
    head = " ".join(p for p in (doc, ver) if p)
    if sec.casefold() in ("all", "*"):
        head += (" " if head else "") + "(all sections)"
    elif sec:
        head += (" " if head else "") + "\u00a7" + sec.lstrip("\u00a7 ")
    return safe_text(f"- {head}: {fact}" if fact else f"- {head}")
