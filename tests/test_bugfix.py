from aieng.bugfix import (PROMPTS, aggregate, count_waste, intervals_overlap,
                          run_bugfix, schedule, is_rate_limited)


def row(tag, verdict="success", status="done", steps=10):
    return {"tag": tag, "verdict": verdict, "status": status, "steps": steps,
            "tokens_in": 1000, "tool_errors": 0, "empty": 0, "gen_errors": 0}


def test_schedule_is_round_robin():
    assert schedule(["v0", "v1"], 2) == [("v0", 1), ("v1", 1), ("v0", 2), ("v1", 2)]


def test_prompts_are_incremental():
    assert PROMPTS["v1"].startswith(PROMPTS["v0"]) and PROMPTS["v2"].startswith(PROMPTS["v1"])
    assert len(PROMPTS["v1"]) > len(PROMPTS["v0"]) and len(PROMPTS["v2"]) > len(PROMPTS["v1"])


def test_v1_documents_tool_parameters():
    assert "path" in PROMPTS["v1"] and "overwrite" in PROMPTS["v1"]
    assert "overwrite" not in PROMPTS["v0"]


def test_count_waste_counts_each_kind_for_own_run_only():
    trace = [{"step": 1, "tool_calls": [{"error": True}, {"error": False}]},
             {"step": 2, "tool_calls": [{"error": True}]}]
    events = [{"run_id": "A", "event": "empty_output"},
              {"run_id": "A", "event": "generation_error"},
              {"run_id": "A", "event": "generation_error"},
              {"run_id": "B", "event": "empty_output"},
              {"run_id": "A", "event": "tool"}]
    assert count_waste(trace, events, "A") == {"tool_errors": 2, "empty": 1, "gen_errors": 2, "total": 5}


def test_aggregate_rates_and_means():
    rows = [row("v0"), row("v0", steps=14),
            row("v0", verdict="failed", status="max_steps", steps=20), row("v1")]
    a = aggregate(rows)
    assert a["v0"]["n"] == 3 and a["v0"]["success"] == 2
    assert abs(a["v0"]["steps"] - 44 / 3) < 1e-9 and a["v0"]["steps_ok"] == 12
    assert a["v0"]["done_wrong"] == 0 and a["v0"]["statuses"] == {"done": 2, "max_steps": 1}


def test_aggregate_flags_done_but_wrong_and_no_success_steps():
    a = aggregate([row("v1", verdict="overfit", status="done"), row("v1", status="error", verdict="failed")])
    assert a["v1"]["done_wrong"] == 1 and a["v1"]["steps_ok"] is None
    assert a["v1"]["success"] == 0 and a["v1"]["infra"] == 1


def test_intervals_overlap():
    assert intervals_overlap((0.2, 0.9), (0.5, 1.0))
    assert not intervals_overlap((0.0, 0.3), (0.5, 1.0))


def test_run_bugfix_builds_row_and_saves_trace(tmp_path, monkeypatch):
    monkeypatch.setattr("aieng.bugfix.S02", tmp_path / "s02")
    fake = {"run_id": "R1", "status": "done", "reason": "", "steps": 1, "tokens_in": 10,
            "tokens_out": 5, "answer": "xong",
            "trace": [{"step": 1, "tool_calls": [
                {"name": "list_dir", "arguments": "{}", "result": "LỖI: x", "error": True}]}]}
    monkeypatch.setattr("aieng.bugfix.run_agent", lambda *a, **k: fake)
    r = run_bugfix("sys", "vX", 1, tmp_path / "log.jsonl")
    assert r["tag"] == "vX" and r["run"] == 1 and r["status"] == "done"
    assert r["verdict"] == "failed" and r["tool_errors"] == 1 and r["empty"] == 0
    assert (tmp_path / "s02" / "traces" / "vX_run1.json").exists()

def test_aggregate_excludes_infra_failures_from_rates():
    rows = [row("v0"), row("v0", status="error", verdict="failed", steps=0),
            row("v0", status="error", verdict="failed", steps=0)]
    a = aggregate(rows)["v0"]
    assert a["n"] == 1 and a["success"] == 1 and a["infra"] == 2
    assert a["statuses"] == {"done": 1, "error": 2}


def test_aggregate_with_only_infra_failures():
    a = aggregate([row("v9", status="error", verdict="failed", steps=0)])["v9"]
    assert a["n"] == 0 and a["ci"] == (0.0, 0.0) and a["steps"] == 0.0 and a["infra"] == 1


def test_is_rate_limited():
    msg = "LLMCallError: Server yêu cầu chờ 864s (lớn hơn 90s), không đợi."
    assert is_rate_limited({"status": "error", "reason": msg})
    assert not is_rate_limited({"status": "error", "reason": "BadRequestError: x"})
    assert not is_rate_limited({"status": "done", "reason": ""})