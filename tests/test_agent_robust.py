import json
from types import SimpleNamespace
from unittest.mock import patch

import openai
import pytest

from aieng import agent
from aieng.agent import read_log
from aieng.llm import LLMCallError

PING = {"ping": lambda: "pong"}


def tc(id_, name, args="{}"):
    return SimpleNamespace(id=id_, function=SimpleNamespace(name=name, arguments=args))


def resp(text="", finish="stop", tool_calls=None, tin=10, tout=10):
    return {"text": text, "finish_reason": finish, "tokens_in": tin, "tokens_out": tout,
            "cost": 0, "seconds": 0.0, "retries": 0, "tool_calls": tool_calls or [],
            "message": SimpleNamespace(content=text or None)}


def call_resp(*calls):
    return resp(tool_calls=list(calls), finish="tool_calls")


def run(items, on_call=None, kwargs_log=None, **kw):
    """items: phản hồi giả theo thứ tự (hoặc Exception để ném); hết danh sách thì lặp lại phần tử cuối."""
    seen, state = [], {"i": 0}

    def fake_chat(messages, **kwargs):
        seen.append([dict(m) for m in messages])
        if kwargs_log is not None:
            kwargs_log.append(kwargs)
        if on_call:
            on_call()
        item = items[min(state["i"], len(items) - 1)]
        state["i"] += 1
        if isinstance(item, Exception):
            raise item
        return item

    with patch("aieng.agent.chat_llm", fake_chat):
        result = agent.run_agent("q", log=lambda s: None, **kw)
    return result, seen


# ---------- log JSONL ----------
def test_jsonl_log_has_expected_events(tmp_path):
    path = tmp_path / "run.jsonl"
    items = [call_resp(tc("c1", "calculate", '{"expression": "2+2"}')), resp("4")]
    res, _ = run(items, log_path=path)
    events = [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines()]
    assert [e["event"] for e in events] == ["run_start", "model", "tool", "model", "run_end"]
    assert {e["run_id"] for e in events} == {res["run_id"]}
    assert all("ts" in e for e in events)
    assert events[2]["name"] == "calculate" and events[2]["error"] is False
    assert events[2]["result"] == "4"
    assert events[-1]["status"] == "done" and events[-1]["steps"] == 2
    assert res["log_path"] == str(path)


def test_log_truncates_long_fields(tmp_path):
    path = tmp_path / "run.jsonl"
    items = [call_resp(tc("c1", "big")), resp("xong")]
    run(items, log_path=path, registry={"big": lambda: "x" * 5000})
    tool_event = [e for e in read_log(path) if e["event"] == "tool"][0]
    assert len(tool_event["result"]) < 600 and "cắt" in tool_event["result"]


def test_unwritable_log_path_does_not_crash_agent(tmp_path):
    blocker = tmp_path / "f.txt"
    blocker.write_text("x", encoding="utf-8")
    res, _ = run([resp("ok")], log_path=blocker / "sub" / "run.jsonl")
    assert res["status"] == "done" and res["log_path"] is None


def test_read_log_skips_corrupt_lines(tmp_path):
    path = tmp_path / "x.jsonl"
    path.write_text('{"event": "a"}\n{"event": "b"\n\n{"event": "c"}\n', encoding="utf-8")
    assert [e["event"] for e in read_log(path)] == ["a", "c"]
    assert read_log(tmp_path / "khong_co.jsonl") == []


# ---------- phát hiện lặp ----------
def test_identical_calls_in_a_row_are_blocked_before_running():
    ran = []
    reg = {"ping": lambda: ran.append(1) or "pong"}
    res, seen = run([call_resp(tc("c", "ping"))], max_steps=10, registry=reg)
    assert res["status"] == "loop" and res["steps"] == 3
    assert len(ran) == 2 and len(seen) == 3
    assert "ping" in res["reason"]


def test_arguments_key_order_does_not_hide_a_loop():
    ran = []
    reg = {"t": lambda x, y: ran.append(1) or "ok"}
    items = [call_resp(tc("a", "t", '{"x": 1, "y": 2}')),
             call_resp(tc("b", "t", '{"y": 2, "x": 1}')),
             call_resp(tc("c", "t", '{"x": 1, "y": 2}'))]
    res, _ = run(items, max_steps=10, registry=reg)
    assert res["status"] == "loop" and len(ran) == 2


def test_alternating_calls_are_not_flagged():
    """Giới hạn đã biết: A, B, A, B không bị coi là lặp."""
    reg = {"a": lambda: "A", "b": lambda: "B"}
    items = [call_resp(tc("1", "a")), call_resp(tc("2", "b")), call_resp(tc("3", "a")),
             call_resp(tc("4", "b")), resp("xong")]
    res, _ = run(items, registry=reg)
    assert res["status"] == "done" and res["steps"] == 5


def test_streak_resets_after_a_different_call():
    reg = {"a": lambda: "A", "b": lambda: "B"}
    items = [call_resp(tc("1", "a")), call_resp(tc("2", "a")), call_resp(tc("3", "b")),
             call_resp(tc("4", "a")), call_resp(tc("5", "a")), resp("xong")]
    res, _ = run(items, registry=reg)
    assert res["status"] == "done" and res["steps"] == 6


# ---------- lỗi tool liên tiếp ----------
def test_consecutive_tool_errors_stop_the_run():
    items = [call_resp(tc("1", "bad1")), call_resp(tc("2", "bad2")),
             call_resp(tc("3", "bad3")), resp("không nên tới đây")]
    res, seen = run(items, max_tool_errors=3)
    assert res["status"] == "tool_errors" and res["steps"] == 3 and len(seen) == 3


def test_error_streak_resets_after_success():
    items = [call_resp(tc("1", "bad1")),
             call_resp(tc("2", "calculate", '{"expression": "1+1"}')),
             call_resp(tc("3", "bad2")), call_resp(tc("4", "bad3")), resp("xong")]
    res, _ = run(items, max_tool_errors=3)
    assert res["status"] == "done"


# ---------- lỗi hạ tầng ----------
def test_api_error_becomes_status_error():
    items = [call_resp(tc("1", "ping")), LLMCallError("hết lượt thử", 5)]
    res, _ = run(items, registry=PING)
    assert res["status"] == "error" and res["steps"] == 1
    assert "LLMCallError" in res["error"] and res["answer"] == ""


def test_sdk_error_becomes_status_error():
    err = openai.APIConnectionError.__new__(openai.APIConnectionError)
    Exception.__init__(err, "mất kết nối")
    res, _ = run([err])
    assert res["status"] == "error" and "APIConnectionError" in res["error"]


def test_programming_errors_are_not_swallowed(tmp_path):
    path = tmp_path / "run.jsonl"
    with pytest.raises(KeyError):
        run([KeyError("lỗi lập trình")], log_path=path)
    last = read_log(path)[-1]
    assert last["event"] == "run_end" and last["status"] == "crashed"


# ---------- thời gian ----------
def test_wall_clock_timeout():
    t = {"now": 0.0}

    def advance():
        t["now"] += 10

    res, seen = run([call_resp(tc("c", "ping"))], on_call=advance, registry=PING,
                    max_steps=10, max_repeats=99, max_seconds=25, clock=lambda: t["now"])
    assert res["status"] == "timeout" and res["steps"] == 3 and len(seen) == 3


# ---------- dừng có báo cáo ----------
def test_wrap_up_after_max_steps():
    kwargs_log = []
    items = [call_resp(tc("1", "ping")), call_resp(tc("2", "ping")),
             resp("Báo cáo: đã gọi ping 2 lần")]
    res, seen = run(items, kwargs_log=kwargs_log, registry=PING,
                    max_steps=2, max_repeats=99, wrap_up=True)
    assert res["status"] == "max_steps" and res["wrapped_up"] is True
    assert res["answer"].startswith("Báo cáo") and res["steps"] == 2
    assert seen[2][-1]["role"] == "user" and seen[2][-2]["role"] == "tool"
    assert kwargs_log[2]["tool_choice"] == "none"


def test_wrap_up_after_loop_keeps_history_valid():
    items = [call_resp(tc("1", "ping")), call_resp(tc("2", "ping")),
             call_resp(tc("3", "ping")), resp("Báo cáo loop")]
    res, seen = run(items, registry=PING, max_steps=10, wrap_up=True)
    assert res["status"] == "loop" and res["steps"] == 3 and res["answer"] == "Báo cáo loop"
    last = seen[3]
    assert last[-1]["role"] == "user" and last[-2]["role"] == "tool"
    for i, m in enumerate(last):  # mọi assistant có tool_calls phải được theo sau bởi đủ message tool
        if m.get("tool_calls"):
            ids = [c["id"] for c in m["tool_calls"]]
            following = [x["tool_call_id"] for x in last[i + 1:i + 1 + len(ids)]]
            assert following == ids


def test_wrap_up_skipped_when_done_or_error():
    res, seen = run([resp("Paris")], wrap_up=True)
    assert res["status"] == "done" and res["wrapped_up"] is False and len(seen) == 1
    res, seen = run([LLMCallError("sập", 5)], wrap_up=True)
    assert res["status"] == "error" and len(seen) == 1


def test_wrap_up_failure_keeps_original_status():
    items = [call_resp(tc("1", "ping")), call_resp(tc("2", "ping")),
             LLMCallError("sập", 5)]
    res, _ = run(items, registry=PING, max_steps=2, max_repeats=99, wrap_up=True)
    assert res["status"] == "max_steps" and res["answer"] == ""
    assert res["wrapped_up"] is False and "LLMCallError" in res["error"]


def test_max_repeats_must_be_at_least_two():
    with pytest.raises(ValueError):
        run([resp("x")], max_repeats=1)

def test_llm_options_are_passed_to_chat_llm():
    kwargs_log = []
    res, _ = run([resp("ok")], kwargs_log=kwargs_log, llm_options={"max_delay": 90})
    assert kwargs_log[0]["max_delay"] == 90 and res["status"] == "done"

class FakeBadRequest(openai.BadRequestError):
    def __init__(self, message, body=None):
        Exception.__init__(self, message)
        self.message, self.body, self.status_code = message, body, 400


PARSE_ERR = ("Error code: 400 - Parsing failed. The model generated output that could not "
             "be parsed. See 'failed_generation' for more details.")


def test_generation_error_is_retried_with_nudge_and_higher_temperature():
    err = FakeBadRequest(PARSE_ERR, body={"error": {"failed_generation": "<xấu>"}})
    kwargs_log = []
    res, seen = run([err, resp("xong")], kwargs_log=kwargs_log)
    assert res["status"] == "done" and len(seen) == 2
    assert "lỗi định dạng" in seen[1][-1]["content"]
    assert kwargs_log[1]["temperature"] > kwargs_log[0]["temperature"]


def test_generation_error_gives_up_and_logs_failed_generation(tmp_path):
    err = FakeBadRequest(PARSE_ERR, body={"error": {"failed_generation": "<xấu>"}})
    path = tmp_path / "run.jsonl"
    res, seen = run([err], max_gen_retries=2, log_path=path)
    assert res["status"] == "error" and len(seen) == 3
    assert "failed_generation" in res["error"]
    events = [e for e in read_log(path) if e["event"] == "generation_error"]
    assert len(events) == 3 and events[0]["failed_generation"] == "<xấu>"


def test_other_400_is_not_retried():
    err = FakeBadRequest("Error code: 400 - The model does not exist.")
    res, seen = run([err, resp("xong")])
    assert res["status"] == "error" and len(seen) == 1


def test_tool_call_validation_error_without_failed_generation_is_retried():
    err = FakeBadRequest(
        "Error code: 400 - Tool call validation failed: attempted to call tool "
        "'read_file<|channel|>commentary' which was not in request.tools"
    )
    res, seen = run([err, resp("xong")])
    assert res["status"] == "done" and len(seen) == 2

def test_empty_answer_after_tool_is_retried_with_nudge(tmp_path):
    path = tmp_path / "run.jsonl"
    items = [call_resp(tc("1", "ping")), resp("", finish="stop"), resp("xong")]
    res, seen = run(items, registry=PING, log_path=path)
    assert res["status"] == "done" and res["steps"] == 3
    assert seen[2][-1]["role"] == "user" and "chưa trả lời" in seen[2][-1]["content"]
    assert seen[2][-2]["role"] == "tool"
    assert "empty_output" in [e["event"] for e in read_log(path)]


def test_empty_answer_gives_up_after_retries():
    res, seen = run([resp("", finish="stop")], max_empty_retries=2, max_steps=10)
    assert res["status"] == "empty" and len(seen) == 3