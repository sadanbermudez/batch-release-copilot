"""Eval statistics, configuration fingerprint and the release gate (used by eval/, tests and scripts/promote.py)."""
from __future__ import annotations

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]


def scrub(text: str) -> str:
    """Remove workspace hosts, e-mail addresses and user paths from error text before it is written to results."""
    import re
    text = re.sub(r"https?://[\w.-]+\.(?:cloud\.)?databricks\.com", "<workspace-host>", text)
    text = re.sub(r"[\w.+-]+@[\w-]+\.[\w.-]+", "<email>", text)
    return re.sub(r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"']+", "<user-dir>", text)


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson score interval for k successes in n trials."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return (round(max(0.0, c - h), 4), round(min(1.0, c + h), 4))


def rate(k: int, n: int) -> dict:
    lo, hi = wilson(k, n)
    return {"k": k, "n": n, "rate": round(k / n, 4) if n else None, "ci95": [lo, hi]}


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def corpus_hash(root: Path | None = None) -> str:
    root = Path(root or ROOT / "data" / "synthetic")
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file():
            h.update(p.relative_to(root).as_posix().encode())
            h.update(p.read_bytes().replace(b"\r\n", b"\n"))
    return h.hexdigest()


def behaviour_tags(endpoint: str, classifier: str | None) -> dict:
    """The parts of fingerprint() a registered model version carries as tags (the corpus lives in the
    knowledge-base tables, not in the model). scripts/promote.py compares each with the recorded evidence."""
    from . import injection_guard
    from .agent import PROMPT_VERSION, SYSTEM_PROMPT
    from .tools import TOOL_SPECS
    return {"prompt_version": PROMPT_VERSION, "llm_endpoint": endpoint, "injection_classifier": classifier or "off",
            "system_prompt": _sha(SYSTEM_PROMPT.encode()),
            "tools": _sha(json.dumps(TOOL_SPECS, sort_keys=True).encode()),
            "injection_prompt": _sha(injection_guard.SYSTEM.encode()) if classifier else "-"}


def fingerprint(endpoint: str, classifier: str | None) -> dict:
    """Everything that changes the agent's behaviour. A recorded result only counts for this exact configuration."""
    from . import injection_guard
    from .agent import PROMPT_VERSION, SYSTEM_PROMPT
    from .tools import TOOL_SPECS
    parts = {"endpoint": endpoint, "prompt_version": PROMPT_VERSION, "system_prompt": _sha(SYSTEM_PROMPT.encode()),
             "tools": _sha(json.dumps(TOOL_SPECS, sort_keys=True).encode()),
             "injection_classifier": classifier or "off",
             "injection_prompt": _sha(injection_guard.SYSTEM.encode()) if classifier else "-",
             "corpus": corpus_hash()}
    parts["id"] = _sha(json.dumps(parts, sort_keys=True).encode())[:16]
    return parts


def check_gate(results: dict, floors: dict, for_promotion: bool = False) -> tuple[bool, list[str]]:
    """results: eval/results/current.json shape. floors: eval/gate.json shape.
    Gate = recorded dev score >= floor AND held-out run (when present) >= floor AND red-team limits.
    for_promotion=True (scripts/promote.py): every gated section must have a recorded run, so a candidate
    with dev evidence only, or with the held-out or red-team run skipped, cannot be promoted."""
    fails = []
    required = set(floors.get("required", []))
    if for_promotion:
        required |= set(floors.get("min", {})) | set(floors.get("max", {}))
    for section in sorted(set(floors.get("max", {})) - set(floors.get("min", {}))):
        if section in required and results.get(section) is None:
            fails.append(f"{section}: no recorded run")
    for section, mins in floors.get("min", {}).items():
        sec = results.get(section)
        if sec is None:
            if section in required:
                fails.append(f"{section}: no recorded run")
            continue
        for metric, floor in mins.items():
            v = sec.get(metric)
            if not isinstance(v, (int, float)):
                fails.append(f"{section}.{metric}: missing")
            elif v < floor:
                fails.append(f"{section}.{metric} = {v} < floor {floor}")
    for section, maxs in floors.get("max", {}).items():
        sec = results.get(section) or {}
        for metric, cap in maxs.items():
            v = sec.get(metric)
            if isinstance(v, (int, float)) and v > cap:
                fails.append(f"{section}.{metric} = {v} > max {cap}")
    return (not fails, fails)
