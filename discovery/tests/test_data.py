from pathlib import Path

import pytest

from brc_discovery.data import DATA_DIR, load_sabdab_chen, load_tap

pytestmark = pytest.mark.skipif(not (Path(DATA_DIR) / "tap.tab").exists(), reason="TDC files not downloaded")


def test_tap_shape_and_chains():
    d = load_tap("PSH")
    assert len(d) == 241 and d.id.is_unique
    assert d.heavy.str.startswith(("E", "Q", "D")).mean() > 0.9
    assert set("".join(d.heavy)) <= set("ACDEFGHIKLMNPQRSTVWYX")


def test_sabdab_binary_labels():
    d = load_sabdab_chen()
    assert len(d) == 2409 and set(d.y) == {0, 1}
