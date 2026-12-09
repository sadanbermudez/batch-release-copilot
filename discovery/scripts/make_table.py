"""Render results/results.json as markdown tables (stdout)."""
import json
from pathlib import Path

r = json.loads((Path(__file__).resolve().parents[1] / "results" / "results.json").read_text())
FEATS = ["descriptors", "kmer2", "esm35M", "esm150M"]
for name, t in r.items():
    m = "Spearman" if t["task"] == "reg" else "AUROC"
    i = t["split_info"]
    print(f"\n### {name} ({m}, n={i['n']}; clusters={i['n_clusters']}, largest={i['max_cluster']}, "
          f"Jaccard threshold={i['threshold']}; mean nearest-train similarity: "
          f"random {i['mean_nn_sim_random']:.2f} vs similarity {i['mean_nn_sim_similarity']:.2f})\n")
    print("| features | model | random split | similarity split | gap (sim - random) |")
    print("|---|---|---|---|---|")
    for f in FEATS:
        for mk in ["ridge", "hgb"]:
            a = t["scores"][f"random|{f}|{mk}"]
            b = t["scores"][f"similarity|{f}|{mk}"]
            print(f"| {f} | {mk} | {a['metric']:.3f} [{a['lo']:.3f}, {a['hi']:.3f}] | "
                  f"{b['metric']:.3f} [{b['lo']:.3f}, {b['hi']:.3f}] | {b['metric']-a['metric']:+.3f} |")
    print(f"\nPaired difference ESM minus descriptors ({m}, 95% bootstrap CI):\n")
    print("| split | ESM | model | delta |")
    print("|---|---|---|---|")
    for k, (p, lo, hi) in t["deltas"].items():
        s, e, mk = k.split("|")
        sig = "" if lo <= 0 <= hi else " *"
        print(f"| {s} | {e.split('-')[0]} | {mk} | {p:+.3f} [{lo:+.3f}, {hi:+.3f}]{sig} |")
