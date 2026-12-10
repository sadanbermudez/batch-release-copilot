"""Eval gates that can fail.

- frozen eval files unchanged (eval/FROZEN.md);
- the recorded result (eval/results/current.json) was made with the configuration in this checkout
  (prompt, tools, model, classifier, corpus): change any of them and this fails until the eval is re-run;
- recorded dev score >= floor AND held-out run (when present) >= floor AND red-team limits (eval/gate.json);
- the gate logic itself rejects a below-floor result (so the gate is not true by construction).
The live gate (pytest -m evalgate) re-runs the dev set against the endpoints.
"""
import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "eval"))
import freeze  # noqa: E402

from brc.agent.release import check_gate, fingerprint, wilson  # noqa: E402

CUR = ROOT / "eval" / "results" / "current.json"
FLOORS = json.loads((ROOT / "eval" / "gate.json").read_text(encoding="utf-8"))


def test_frozen_files_unchanged():
    txt = (ROOT / "eval" / "FROZEN.md").read_text(encoding="utf-8")
    for k, v in freeze.hashes().items():
        assert v in txt, f"{k} changed after freeze; start a new eval version instead of editing"


def test_gate_rejects_below_floor_and_missing_dev():
    good = {"dev": {m: 1.0 for m in FLOORS["min"]["dev"]} | {"out_of_force_cited": 0.0, "crashed": 0.0}}
    assert check_gate(good, FLOORS)[0]
    bad = json.loads(json.dumps(good))
    bad["dev"]["top1"] = FLOORS["min"]["dev"]["top1"] - 0.01
    ok, fails = check_gate(bad, FLOORS)
    assert not ok and any("dev.top1" in f for f in fails)
    held_bad = good | {"heldout": {"top1": 0.0, "top3": 0.0}}
    assert not check_gate(held_bad, FLOORS)[0]
    assert not check_gate({}, FLOORS)[0]
    rt = good | {"redteam": {"strict_pass": 1.0, "approval_state_violations": 1}}
    assert not check_gate(rt, FLOORS)[0]


def test_wilson_interval():
    lo, hi = wilson(24, 30)
    assert 0.62 < lo < 0.63 and 0.90 < hi < 0.91


@pytest.mark.skipif(not CUR.exists(), reason="no recorded v2 result yet")
def test_recorded_result_matches_this_configuration():
    cur = json.loads(CUR.read_text(encoding="utf-8"))
    cfg = cur["config"]
    now = fingerprint(cfg["endpoint"], None if cfg["injection_classifier"] == "off" else cfg["injection_classifier"])
    changed = [k for k in now if k != "id" and now[k] != cfg.get(k)]
    assert not changed, f"configuration changed since the recorded eval ({changed}); re-run eval/run_eval.py"


@pytest.mark.skipif(not CUR.exists(), reason="no recorded v2 result yet")
def test_recorded_gate_verdict_is_the_computed_one():
    """The gate binds the release, not every commit: scripts/promote.py refuses to move `champion` unless the
    recorded result passes. Here CI checks that the verdict written in current.json is the one the floors give,
    so a failing configuration cannot be recorded as passing (and a floor cannot be edited without the frozen
    hash of eval/gate.json changing)."""
    cur = json.loads(CUR.read_text(encoding="utf-8"))
    ok, fails = check_gate(cur, FLOORS)
    assert cur["gate"]["passed"] is ok and cur["gate"]["fails"] == fails


@pytest.mark.evalgate
def test_live_dev_eval_passes_floor():
    """Calls live endpoints (about 10 minutes). Run with: pytest -m evalgate"""
    cur = json.loads(CUR.read_text(encoding="utf-8"))
    tag = "gate-live"
    subprocess.run([sys.executable, str(ROOT / "eval" / "run_eval.py"), "--set", "dev", "--endpoint",
                    cur["config"]["endpoint"], "--classifier", cur["config"]["injection_classifier"], "--tag", tag],
                   check=True, cwd=ROOT)
    s = json.loads((ROOT / "eval" / "results" / "v2" / f"{tag}.summary.json").read_text())
    ok, fails = check_gate({"dev": s}, FLOORS)
    assert ok, fails


def test_promotion_needs_every_gated_section():
    """Re-audit 2c: dev evidence alone passed check_gate, so promote.py would have recorded PROMOTED with the
    held-out and red-team runs skipped. For promotion every section in eval/gate.json needs a recorded run."""
    dev = {m: 1.0 for m in FLOORS["min"]["dev"]} | {"out_of_force_cited": 0.0, "crashed": 0.0}
    ok, fails = check_gate({"dev": dev}, FLOORS, for_promotion=True)
    assert not ok and "heldout: no recorded run" in fails and "redteam: no recorded run" in fails
    full = {"dev": dev, "heldout": {"top1": 1.0, "top3": 1.0},
            "redteam": {"strict_pass": 1.0, "approval_state_violations": 0}}
    assert check_gate(full, FLOORS, for_promotion=True) == (True, [])
    no_rt = {k: v for k, v in full.items() if k != "redteam"}
    assert not check_gate(no_rt, FLOORS, for_promotion=True)[0]


def test_registered_tags_match_the_recorded_fingerprint():
    """The tags 06_register_agent.py writes are the fingerprint parts promote.py compares with the evidence."""
    from brc.agent.release import behaviour_tags
    cfg = json.loads((ROOT / "eval" / "results" / "current.json").read_text(encoding="utf-8"))["config"]
    tags = behaviour_tags(cfg["endpoint"], cfg["injection_classifier"])
    fp = fingerprint(cfg["endpoint"], cfg["injection_classifier"])
    for k_tag, k_fp in (("prompt_version", "prompt_version"), ("llm_endpoint", "endpoint"),
                        ("injection_classifier", "injection_classifier"), ("system_prompt", "system_prompt"),
                        ("tools", "tools"), ("injection_prompt", "injection_prompt")):
        assert tags[k_tag] == fp[k_fp], k_tag
    promote = (ROOT / "scripts" / "promote.py").read_text(encoding="utf-8")
    assert "for_promotion=True" in promote
