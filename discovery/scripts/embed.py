"""Embed unique heavy/light chains with ESM-2 and cache to data/emb/. Run: python -I scripts/embed.py MODEL"""
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from brc_discovery.data import load_sabdab_chen, load_tap  # noqa: E402
from brc_discovery.features import esm_embed  # noqa: E402

model = sys.argv[1]
tag = model.split("_")[1]  # t12 / t30
chains = sorted(
    {*load_tap("PSH").heavy, *load_tap("PSH").light, *load_sabdab_chen().heavy, *load_sabdab_chen().light}
)
print(len(chains), "unique chains", flush=True)
t = time.time()
import torch  # noqa: E402

torch.set_num_threads(4)
emb = esm_embed(chains, f"facebook/{model}", batch_size=8)
out = ROOT / "data" / "emb"
out.mkdir(exist_ok=True, parents=True)
np.save(out / f"{tag}.npy", emb)
(out / "chains.txt").write_text("\n".join(chains))
print(model, emb.shape, f"{time.time()-t:.0f}s", flush=True)
