"""Run all experiments. python -I scripts/run_experiments.py  -> results/results.json (+ MLflow)."""
import json
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from brc_discovery import features as F  # noqa: E402
from brc_discovery.data import TAP_LABELS, load_sabdab_chen, load_tap  # noqa: E402
from brc_discovery.evaluate import bootstrap, oof_predict  # noqa: E402
from brc_discovery.splits import group_folds, jaccard_matrix, pick_threshold, random_folds  # noqa: E402

SEEDS = [0, 1, 2]
FEATS = ["descriptors", "kmer2", "esm35M", "esm150M"]
MODELS = ["ridge", "hgb"]


def chain_emb(tag):
    p = ROOT / "data" / "emb"
    if not (p / f"{tag}.npy").exists():
        return None
    chains = (p / "chains.txt").read_text().split("\n")
    return dict(zip(chains, np.load(p / f"{tag}.npy"), strict=True))


def build(df):
    h, lt = df.heavy.tolist(), df.light.tolist()
    out = {
        "descriptors": np.hstack([F.descriptor_matrix(h), F.descriptor_matrix(lt)]),
        "kmer2": np.hstack([F.kmer_counts(h), F.kmer_counts(lt)]),
    }
    for name, tag in [("esm35M", "t12"), ("esm150M", "t30")]:
        e = chain_emb(tag)
        if e is not None:
            out[name] = np.hstack([np.stack([e[s] for s in h]), np.stack([e[s] for s in lt])])
    return out


def run_task(name, df, task, results, mlf):
    y = df.y.to_numpy().astype(float)
    seqs = (df.heavy + df.light).tolist()
    sim = jaccard_matrix(seqs, 3)
    th, groups = pick_threshold(sim)
    sizes = np.bincount(groups)
    info = {"threshold": th, "n_clusters": int(len(sizes)), "max_cluster": int(sizes.max()),
            "n": len(y)}
    # leakage gauge: mean over test rows of the highest 3-mer Jaccard to any training row
    for split in ["random", "similarity"]:
        fo = random_folds(len(y), 5, 0) if split == "random" else group_folds(groups, 5, 0)
        nn = [sim[np.ix_(fo == f, fo != f)].max(1) for f in range(5)]
        info[f"mean_nn_sim_{split}"] = float(np.concatenate(nn).mean())
    print(name, info, flush=True)
    feats = build(df)
    res = {}
    for split in ["random", "similarity"]:
        fold_sets = [random_folds(len(y), 5, s) if split == "random"
                     else group_folds(groups, 5, s) for s in SEEDS]
        for fn, x in feats.items():
            for mk in MODELS:
                t = time.time()
                oofs = [oof_predict(x, y, fo, mk, task) for fo in fold_sets]
                pt, lo, hi = bootstrap(y, oofs, task)
                res[f"{split}|{fn}|{mk}"] = {"metric": pt, "lo": lo, "hi": hi, "oofs": [o.tolist() for o in oofs]}
                print(f"{name} {split:10s} {fn:12s} {mk:5s} {pt:.3f} [{lo:.3f},{hi:.3f}] {time.time() - t:.0f}s",
                      flush=True)
                if mlf:
                    with mlf.start_run(run_name=f"{name}|{split}|{fn}|{mk}"):
                        mlf.log_params({"task": name, "split": split, "features": fn, "model": mk,
                                        "n": len(y), "cluster_threshold": th})
                        mlf.log_metrics({"metric": pt, "ci_lo": lo, "ci_hi": hi})
    # paired deltas ESM - descriptors (best model per feature judged by random split is NOT used;
    # we report both models)
    deltas = {}
    for split in ["random", "similarity"]:
        for fn in [f for f in feats if f.startswith("esm")]:
            for mk in MODELS:
                a = res[f"{split}|{fn}|{mk}"]["oofs"]
                b = res[f"{split}|descriptors|{mk}"]["oofs"]
                d = bootstrap(y, [np.array(o) for o in a], task, other=[np.array(o) for o in b])
                deltas[f"{split}|{fn}-descriptors|{mk}"] = d
    for r in res.values():
        r.pop("oofs")
    results[name] = {"task": task, "split_info": info, "scores": res, "deltas": deltas}


def main():
    results = {}
    mlf = None
    try:
        import mlflow
        mlflow.set_tracking_uri(f"sqlite:///{ROOT / 'mlflow.db'}")
        mlflow.set_experiment("b6-antibody-developability")
        mlf = mlflow
    except Exception as e:  # noqa: BLE001
        print("mlflow off:", e)
    tasks = [(f"TAP-{lab}", load_tap(lab), "reg") for lab in TAP_LABELS]
    tasks.append(("SAbDab-Chen", load_sabdab_chen(), "clf"))
    only = sys.argv[1:]
    for name, df, task in tasks:
        if only and name not in only:
            continue
        run_task(name, df, task, results, mlf)
        (ROOT / "results").mkdir(exist_ok=True)
        (ROOT / "results" / "results.json").write_text(json.dumps(results, indent=1))


if __name__ == "__main__":
    main()
