import logging
from pathlib import Path

import pytest

from brc_lab.approvals import ApprovalStore, make_dev_zone
from brc_lab.bench import Bench
from brc_lab.demo import demo_samples
from brc_lab.service import LabService

logging.disable(logging.INFO)


@pytest.fixture
def truth():
    return demo_samples(12)


@pytest.fixture
def bench(truth):
    b = Bench.start_local(truth, seed=1)
    yield b
    b.stop()


def make_zone(base):
    return make_dev_zone(Path(base), [
        {"id": "qa.jsmith", "roles": ["qa_approver"]}, {"id": "qa.eval", "roles": ["qa_approver"]},
        {"id": "qa.other", "roles": ["qa_approver"]}, {"id": "intern", "roles": ["viewer"]},
        {"id": "agent", "roles": ["qa_approver"]}])          # even if listed, the agent can never approve


def make_service(bench, tmp_path, **kw):
    """LabService (agent side, public key only) plus a human-side store for approving."""
    cfg, key = make_zone(Path(tmp_path) / "zone")
    svc = LabService(bench, Path(tmp_path) / "state", approver_config=cfg, **kw)
    svc.human = ApprovalStore(svc.root, ttl_s=svc.approvals.ttl_s, config=cfg, signing_key_file=key)
    svc.human.clock = lambda: svc.approvals.clock()
    return svc


@pytest.fixture
def svc(bench, tmp_path):
    return make_service(bench, tmp_path)


def samples(n=12, buffer="PBS"):
    return [{"id": f"S{i:02d}", "buffer": buffer} for i in range(1, n + 1)]


def approve(svc, request_id, who="qa.jsmith"):
    return svc.human.decide(request_id, who, True)
