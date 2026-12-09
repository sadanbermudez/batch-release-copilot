"""python eval/run_eval.py [model]  -> eval/results/eval_<model>.json"""
import asyncio
import json
import logging
import sys
import tempfile
from pathlib import Path

logging.disable(logging.INFO)
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from brc_lab.evalkit import run_all  # noqa: E402
from brc_lab.llm import DEFAULT_MODEL, DatabricksLLM  # noqa: E402

model = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_MODEL
llm = DatabricksLLM(model)
root = Path(tempfile.mkdtemp())
res = asyncio.run(run_all(llm, root))
n = sum(r["passed"] for r in res)
out = {"model": model, "passed": n, "total": len(res), "llm_calls": llm.calls, "cases": res}
Path(__file__).with_name("results").joinpath(f"eval_{model}.json").write_text(json.dumps(out, indent=1))
print(f"{model}: {n}/{len(res)} passed, {llm.calls} LLM calls")
