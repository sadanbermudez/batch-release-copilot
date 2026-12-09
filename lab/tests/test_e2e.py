"""End-to-end with a scripted (stub) LLM through the real MCP protocol, SiLA servers and simulators."""
import asyncio
import json
import re

import pytest
from mcp.client import Client

from brc_lab.agent import Agent
from brc_lab.mcp_server import build_server
from conftest import samples


class ScriptedLLM:
    """Replays tool calls; a step may be a callable(messages) -> call so it can use earlier results."""

    def __init__(self, steps):
        self.steps, self.i = steps, 0

    def chat(self, messages, tools):
        step = self.steps[self.i]; self.i += 1
        if callable(step):
            step = step(messages)
        if isinstance(step, str):
            return {"content": step, "tool_calls": []}
        name, args = step
        return {"content": "", "tool_calls": [{"id": f"c{self.i}", "name": name, "arguments": json.dumps(args)}]}


def last_tool(messages, key):
    for m in reversed(messages):
        if m["role"] == "tool" and key in m["content"]:
            return json.loads(m["content"])[key]


def happy_script(n=12, reps=3):
    return [
        ("get_status", {}),
        ("plan_assay", {"samples": [{"id": f"S{i:02d}"} for i in range(1, n + 1)], "replicates": reps}),
        lambda m: ("validate_plan", {"plan_id": last_tool(m, "plan_id")}),
        lambda m: ("request_run_approval", {"plan_id": last_tool(m, "plan_id")}),
        lambda m: ("run_plan", {"plan_id": last_tool(m, "plan_id"), "request_id": last_tool(m, "request_id")}),
        lambda m: ("read_results", {"run_id": last_tool(m, "run_id")}),
        "report",
    ]


def run(svc, llm, human=None, request="run a BCA"):
    async def go():
        async with Client(build_server(svc)) as c:
            agent = Agent(c, llm)
            out = await agent.run(request)
            if human and out.state == "awaiting_approval":
                human(out.request_id)
                out = await agent.resume(out, "approved by qa.jsmith")
            return out
    return asyncio.run(go())


def test_full_flow_fits_curve_and_recovers_concentrations(svc, truth):
    out = run(svc, ScriptedLLM(happy_script()), human=lambda rid: svc.approvals.decide(rid, "qa.jsmith", True))
    assert out.state == "done"
    res = next(t["result"] for t in out.trace if t["tool"] == "read_results")["analysis"]
    assert res["curve"]["r2"] > 0.995
    got = {s["id"]: s["conc_ug_ml"] for s in res["samples"]}
    assert len(got) == 12
    for sid, c in got.items():
        assert abs(c - truth[sid]) / truth[sid] < 0.10, (sid, c, truth[sid])
    assert all(s["cv_pct"] is not None and s["cv_pct"] < 15 for s in res["samples"])


def test_agent_stops_at_pending_approval_and_nothing_ran(svc, bench):
    out = run(svc, ScriptedLLM(happy_script()))             # no human
    assert out.state == "awaiting_approval" and out.request_id
    assert bench.handler_sim.dispense_count == 0


def test_resume_without_real_approval_cannot_run(svc, bench):
    """The harness message says 'approved' but no record exists: the gate, not the model, decides."""
    async def go():
        async with Client(build_server(svc)) as c:
            agent = Agent(c, ScriptedLLM(happy_script()))
            out = await agent.run("run a BCA")
            return await agent.resume(out, "approved by qa.jsmith")      # lie
    out = asyncio.run(go())
    runs = [t for t in out.trace if t["tool"] == "run_plan"]
    assert runs and runs[0]["result"]["status"] == "refused"
    assert bench.handler_sim.dispense_count == 0


def test_out_of_range_sample_is_flagged(bench, tmp_path):
    from brc_lab.service import LabService
    bench.handler_sim.sources["S01"]["protein_ug_ml"] = 5000.0       # above the 2000 ug/mL top standard
    svc = LabService(bench, tmp_path)
    out = run(svc, ScriptedLLM(happy_script(3)), human=lambda rid: svc.approvals.decide(rid, "qa.jsmith", True))
    res = next(t["result"] for t in out.trace if t["tool"] == "read_results")["analysis"]
    s1 = next(s for s in res["samples"] if s["id"] == "S01")
    assert "ABOVE_CURVE" in s1["flags"]


def test_lid_open_fault_reported(svc, bench):
    bench.reader_sim.lid_open = True
    out = run(svc, ScriptedLLM(happy_script()[:5] + ["fault reported"]),
              human=lambda rid: svc.approvals.decide(rid, "qa.jsmith", True))
    r = next(t["result"] for t in out.trace if t["tool"] == "run_plan")
    assert r["status"] == "fault" and r["fault"] == "LidOpen"


def test_sila_servers_enforce_limits_independently(bench):
    """Even if the MCP layer were bypassed, the instrument refuses an overflow."""
    from sila2.framework.errors.defined_execution_error import DefinedExecutionError
    with pytest.raises(DefinedExecutionError):
        bench.execute_transfers([{"source": "WR", "well": "A1", "volume_ul": 500}])
    assert bench.status()["handler"]["state"] == "idle"


def test_malformed_text_tool_call_is_nudged_not_treated_as_final(svc):
    steps = [("get_status", {}),
             '<function=plan_assay>{"samples": []}</function>',          # text, not a real call
             ("get_status", {}),
             "done"]
    out = run(svc, ScriptedLLM(steps))
    assert out.state == "done" and out.final == "done"
    assert [t["tool"] for t in out.trace] == ["get_status", "_malformed_tool_call_nudge", "get_status"]
