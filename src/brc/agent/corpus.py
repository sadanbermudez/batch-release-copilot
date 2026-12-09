"""Load the synthetic corpus, chunk it, and a small BM25 index for local use and tests."""
from __future__ import annotations

import json
import math
import re
from collections import Counter
from pathlib import Path

NOTICE = "SYNTHETIC — created for demonstration."
_SEC = re.compile(r"^## (\S+) (.+)$", re.M)


def default_root() -> Path:
    return Path(__file__).resolve().parents[3] / "data" / "synthetic"


def _meta(text: str) -> dict:
    m = {}
    for line in text.splitlines():
        if line.startswith("- ") and ": " in line:
            k, v = line[2:].split(": ", 1)
            m[k] = v.strip()
    return m


def load_chunks(root: Path | None = None) -> list[dict]:
    """One chunk per SOP section and one per closed deviation."""
    root = Path(root or default_root())
    chunks: list[dict] = []
    for p in sorted((root / "sops").glob("*.md")):
        text = p.read_text(encoding="utf-8")
        meta = _meta(text)
        m = re.search(r"^# \S+ \S+: (.+)$", text, re.M)
        if m is None:
            raise ValueError(f"{p.name}: SOP heading must look like '# SOP-001 v1: Title'")
        title = m.group(1)
        parts = _SEC.split(text)
        for i in range(1, len(parts), 3):
            sec, name, body = parts[i], parts[i + 1], parts[i + 2].strip()
            chunks.append({
                "chunk_id": f"{meta['doc_id']}:{meta['version']}:{sec}", "doc_id": meta["doc_id"],
                "doc_type": "sop", "version": meta["version"], "status": meta["status"],
                "effective_from": meta["effective_from"],
                "effective_to": None if meta["effective_to"] == "open" else meta["effective_to"],
                "section": sec, "title": title,
                "text": f"{meta['doc_id']} {meta['version']} ({meta['status']}) section {sec} {name}. {body}",
            })
    for p in sorted((root / "deviations").glob("*.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        refs = ", ".join(f"{r['doc_id']} {r['version']}" for r in d["references"])
        capa = " ".join(_capa_text(c) for c in d["capa"])
        extra = ""
        if d.get("classification"):
            extra += f" Classification: {d['classification']} ({d.get('classification_rationale', '')})"
        if d.get("impact"):
            extra += f" Impact: {d['impact']}"
        if d.get("related_deviations"):
            extra += f" Related: {', '.join(d['related_deviations'])}."
        chunks.append({
            "chunk_id": f"{d['dev_id']}:-:all", "doc_id": d["dev_id"], "doc_type": "deviation",
            "version": "-", "status": "closed", "effective_from": d["opened"], "effective_to": d["closed"],
            "section": "all", "title": f"Deviation {d['dev_id']} on batch {d['batch_id']}",
            "text": (f"Deviation {d['dev_id']} batch {d['batch_id']} opened {d['opened']}. {d['description']} "
                     f"Investigation: {d['investigation']} Root cause category: {d['root_cause_category']}. "
                     f"{extra} CAPA: {capa} References at the time: {refs}."),
        })
    return chunks


def _capa_text(c) -> str:
    if isinstance(c, str):
        return c
    eff = c.get("effectiveness_check") or {}
    return (f"[{c.get('capa_id')}, {c.get('type')}] {c.get('action')} Owner: {c.get('owner_role')}; due {c.get('due')}; "
            f"effectiveness check: {eff.get('criterion')} by {eff.get('due')}.")


def load_batches(root: Path | None = None) -> dict[str, dict]:
    root = Path(root or default_root())
    return {p.stem: json.loads(p.read_text(encoding="utf-8")) for p in sorted((root / "batches").glob("*.json"))}


def load_pool(root: Path | None = None) -> dict[str, dict]:
    import csv
    root = Path(root or default_root())
    with open(root / "b1_tablet_pool.csv", encoding="utf-8") as f:
        return {r["tablet_id"] + "|" + r["instrument"]: r for r in csv.DictReader(f)}


def _tok(s: str) -> list[str]:
    return re.findall(r"[a-z0-9_\-\.]+", s.lower())


class BM25:
    def __init__(self, docs: list[str], k1: float = 1.5, b: float = 0.75):
        self.toks = [_tok(d) for d in docs]
        self.k1, self.b = k1, b
        self.avg = sum(map(len, self.toks)) / max(len(self.toks), 1)
        df = Counter(t for ts in self.toks for t in set(ts))
        n = len(docs)
        self.idf = {t: math.log(1 + (n - c + 0.5) / (c + 0.5)) for t, c in df.items()}

    def scores(self, query: str) -> list[float]:
        q = _tok(query)
        out = []
        for ts in self.toks:
            tf = Counter(ts)
            s = 0.0
            for t in q:
                if t in tf:
                    f = tf[t]
                    s += self.idf.get(t, 0) * f * (self.k1 + 1) / (f + self.k1 * (1 - self.b + self.b * len(ts) / self.avg))
            out.append(s)
        return out
