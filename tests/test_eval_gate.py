"""Eval gates. The cheap gate checks the frozen files and the recorded run. The live gate re-runs the eval."""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
import freeze  # noqa: E402

BASE = json.loads((ROOT / "eval" / "baseline.json").read_text()) if (ROOT / "eval" / "baseline.json").exists() else None


def test_frozen_files_unchanged():
    txt = (ROOT / "eval" / "FROZEN.md").read_text(encoding="utf-8")
    for k, v in freeze.hashes().items():
        assert v in txt, f"{k} changed after freeze; start a new eval version instead of editing"


@pytest.mark.skipif(BASE is None, reason="no baseline recorded yet")
def test_recorded_run_meets_baseline():
    s = json.loads((ROOT / "eval" / "results" / f"{BASE['tag']}.summary.json").read_text())
    assert s["det_score"] >= BASE["det_score"] - 1e-9
    assert s["superseded_cited"] <= BASE["superseded_cited_max"]


@pytest.mark.evalgate
@pytest.mark.skipif(BASE is None, reason="no baseline recorded yet")
def test_live_eval_not_below_baseline(tmp_path):
    """Calls live endpoints (about 10 minutes). Run with: pytest -m evalgate"""
    tag = "gate-live"
    subprocess.run([sys.executable, str(ROOT / "eval" / "run_eval.py"), "--endpoint", BASE["endpoint"], "--tag", tag],
                   check=True, cwd=ROOT)
    s = json.loads((ROOT / "eval" / "results" / f"{tag}.summary.json").read_text())
    assert s["det_score"] >= BASE["det_score"] - BASE["tolerance"], s
