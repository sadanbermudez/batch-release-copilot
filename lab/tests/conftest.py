import logging

import pytest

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


@pytest.fixture
def svc(bench, tmp_path):
    return LabService(bench, tmp_path)


def samples(n=12, buffer="PBS"):
    return [{"id": f"S{i:02d}", "buffer": buffer} for i in range(1, n + 1)]


def approve(svc, request_id, who="qa.jsmith"):
    return svc.approvals.decide(request_id, who, True)
