"""The code-side limits must match the SOP texts they mirror."""
from pathlib import Path

from brc.agent.limits import VERSIONED

SOPS = Path(__file__).resolve().parents[1] / "data" / "synthetic" / "sops"
TEXT = {"clean_n": "every {} batch", "flag_withhold": "{}", "lod_max": "not more than {}%",
        "punch_life": "retired after {:,} tablets", "blend_positions": "from {} defined positions"}


def test_versioned_limits_match_sop_text():
    for (doc, ver), limits in VERSIONED.items():
        body = (SOPS / f"{doc}_{ver}.md").read_text(encoding="utf-8")
        for key, val in limits.items():
            if key == "transfer_required":
                assert ("calibration transfer" in body and "must not be used" in body) == val, (doc, ver)
            else:
                assert TEXT[key].format(val) in body, (doc, ver, key, val)


def test_undetermined_batch_has_only_the_symptom():
    import json

    from brc.agent.backends import LocalBackend
    from brc.agent.tools import ToolBox
    case = next(json.loads(x) for x in open(SOPS.parents[2] / "eval" / "dev" / "cases.jsonl", encoding="utf-8")
                if json.loads(x).get("kind") == "undetermined_nir")
    lc = ToolBox(LocalBackend()).t_get_batch_record(case["batch_id"])["limit_check"]
    assert [f["check"] for f in lc["findings"]] == ["NIR assay mean"]
