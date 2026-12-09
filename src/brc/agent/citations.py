"""Deterministic citations for a draft: taken from the evidence of the (already guarded) hypotheses."""
from __future__ import annotations


def citations_from_evidence(hypotheses: list[dict]) -> list[dict]:
    """Unique {doc_id, version, section} from every hypothesis' evidence, in first-seen order. Empty fields dropped."""
    out, seen = [], set()
    for h in hypotheses or []:
        for e in (h or {}).get("evidence") or []:
            if not isinstance(e, dict) or not str(e.get("doc_id") or "").strip():
                continue
            c = {"doc_id": str(e["doc_id"]).strip()}
            for k in ("version", "section"):
                v = str(e.get(k) if e.get(k) is not None else "").strip()
                if v and v != "-":
                    c[k] = v
            key = (c["doc_id"], c.get("version"), c.get("section"))
            if key not in seen:
                seen.add(key)
                out.append(c)
    return out


def fill_citations(draft: dict | None, hypotheses: list[dict]) -> dict | None:
    """Return the draft with its citations list extended by the evidence citations (existing ones kept)."""
    if not isinstance(draft, dict):
        return draft
    have = [c for c in (draft.get("citations") or []) if isinstance(c, dict)]
    keys = {(c.get("doc_id"), c.get("version"), c.get("section")) for c in have}
    extra = [c for c in citations_from_evidence(hypotheses) if (c["doc_id"], c.get("version"), c.get("section")) not in keys]
    return dict(draft, citations=have + extra)
