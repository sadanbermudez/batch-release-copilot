from pathlib import Path

import pytest

DATA = Path(__file__).resolve().parents[1] / "data/raw/shootout/nir_shootout_2002.mat"


@pytest.fixture(scope="session")
def tidy():
    if not DATA.exists():
        pytest.skip("raw data missing: run scripts/get_data.sh")
    from brc.data import load_tidy

    return load_tidy(DATA)


@pytest.fixture(scope="session")
def assay_result(tidy):
    from brc.experiment import run_target

    return run_target(tidy, "assay")
