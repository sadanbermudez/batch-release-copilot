"""Realism and integrity checks on the generated synthetic corpus (gxp review, section 4)."""
import json
import re
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data" / "synthetic"


def _devs():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "deviations").glob("*.json"))]


def _batches():
    return [json.loads(p.read_text(encoding="utf-8")) for p in sorted((DATA / "batches").glob("*.json"))]


def test_no_template_placeholders_leak():
    for p in (DATA / "sops").glob("*.md"):
        assert not re.search(r"\{[a-z_]+\}", p.read_text(encoding="utf-8")), p.name


def test_classification_mix_is_mostly_minor_with_rationale():
    devs = _devs()
    c = Counter(d["classification"] for d in devs)
    assert c["minor"] / len(devs) >= 0.55 and c["critical"] >= 1
    assert all(d["classification_rationale"] for d in devs)


def test_capa_has_owner_due_date_and_effectiveness_check():
    for d in _devs():
        assert d["capa"]
        for a in d["capa"]:
            assert a["type"] in ("correction", "corrective", "preventive")
            assert a["owner_role"] and a["due"] > d["opened"] and a["effectiveness_check"]["criterion"]


def test_dispositions_vary_and_oos_exists():
    bs = _batches()
    disp = Counter(b["disposition"]["status"] for b in bs)
    assert disp["rejected"] >= 2 and disp["on hold"] >= 1 and disp["released with QP comment"] >= 1
    assert sum(bool(b["qc_release_tests"]["oos"]) for b in bs) >= 5
    assert sum(bool(b["qc_release_tests"]["oot"]) for b in bs) >= 1
    assert sum(len(b["closed_deviations"]) > 0 for b in bs) / len(bs) < 0.2  # deviations on a minority


def test_nir_is_at_line_with_five_tablets():
    b = _batches()[0]
    assert "at-line" in b["equipment"]["nir_mode"] and len(b["in_process_controls"]["soft_sensor_tablet_ids"]) == 5
    sop = (DATA / "sops" / "SOP-NIR-003_v3.md").read_text(encoding="utf-8")
    assert "not an in-line probe" in sop.lower() or "It is not an in-line probe" in sop
    assert "2 or more of the 5" in sop


def test_recurrences_are_linked():
    assert any(d["related_deviations"] for d in _devs())


def test_eval_sets_have_pre_revision_cases_and_provenance():
    for path in ("eval/dev/cases.jsonl", "eval/heldout/cases.jsonl"):
        cases = [json.loads(x) for x in (ROOT / path).read_text(encoding="utf-8").splitlines()]
        assert sum(c["pre_revision"] for c in cases) >= 3, path
        assert all(c["provenance"]["author"] for c in cases)
    held = [json.loads(x) for x in (ROOT / "eval/heldout/cases.jsonl").read_text(encoding="utf-8").splitlines()]
    assert all(c["provenance"]["used_for_tuning"] is False for c in held)
    assert sum(c["expected_category"] == "undetermined" for c in held) >= 3
