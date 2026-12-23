from types import SimpleNamespace
from unittest.mock import patch

from aieng import agent


def tc(id_, name, args):
    return SimpleNamespace(id=id_, function=SimpleNamespace(name=name, arguments=args))


def resp(text="", finish="stop", tool_calls=None, tin=10, tout=10):
    return {"text": text, "finish_reason": finish, "tokens_in": tin, "tokens_out": tout,
            "cost": 0, "seconds": 0.0, "retries": 0,
            "tool_calls": tool_calls or [],
            "message": SimpleNamespace(content=text or None)}


def run(items, question="q", **kw):
    """items: các phản hồi giả theo thứ tự; hết danh sách thì lặp lại phần tử cuối."""
    seen, state = [], {"i": 0}

    def fake_chat(messages, **kwargs):
        seen.append([dict(m) for m in messages])
        item = items[min(state["i"], len(items) - 1)]
        state["i"] += 1
        return item

    with patch("aieng.agent.chat_llm", fake_chat):
        result = agent.run_agent(question, log=lambda s: None, **kw)
    return result, seen


def test_answers_without_tools():
    res, seen = run([resp("Paris")])
    assert res["status"] == "done" and res["steps"] == 1 and res["answer"] == "Paris"
    assert len(seen) == 1


def test_one_tool_then_answer():
    calls = [tc("c1", "calculate", '{"expression": "2+2"}')]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls"), resp("Kết quả là 4")])
    assert res["status"] == "done" and res["steps"] == 2 and res["answer"] == "Kết quả là 4"
    assert len(seen) == 2


def test_tool_message_matches_call_id():
    calls = [tc("c1", "calculate", '{"expression": "2+2"}')]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls"), resp("4")])
    last = seen[1][-1]
    assert last["role"] == "tool" and last["tool_call_id"] == "c1" and last["content"] == "4"
    assert seen[1][-2]["role"] == "assistant"
    assert seen[1][-2]["tool_calls"][0]["id"] == "c1"


def test_multiple_tool_calls_in_one_step():
    calls = [tc("a", "calculate", '{"expression": "1+1"}'),
             tc("b", "calculate", '{"expression": "3*3"}')]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls"), resp("xong")])
    tool_msgs = [m for m in seen[1] if m["role"] == "tool"]
    assert [m["tool_call_id"] for m in tool_msgs] == ["a", "b"]
    assert [m["content"] for m in tool_msgs] == ["2", "9"]
    assert res["steps"] == 2


def test_max_steps_stops_runaway():
    calls = [tc("c", "get_current_time", "{}")]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls")],
                    max_steps=3, max_repeats=99)
    assert res["status"] == "max_steps" and res["steps"] == 3 and len(seen) == 3


def test_tool_error_does_not_stop_loop():
    calls = [tc("c1", "khong_co_tool", "{}")]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls"),
                     resp("Xin lỗi, không có tool đó")])
    assert res["status"] == "done"
    assert seen[1][-1]["content"].startswith("LỖI")
    assert res["trace"][0]["tool_calls"][0]["error"] is True


def test_empty_answer_status():
    res, _ = run([resp("", finish="stop")])
    assert res["status"] == "empty"


def test_truncated_answer_status():
    res, _ = run([resp("", finish="length")])
    assert res["status"] == "truncated"


def test_token_budget_stops():
    calls = [tc("c", "get_current_time", "{}")]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls", tin=600, tout=600)],
                    max_steps=10, token_budget=2000)
    assert res["status"] == "token_budget" and res["steps"] == 2


def test_history_grows_between_steps():
    calls = [tc("c1", "calculate", '{"expression": "1+1"}')]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls"), resp("2")])
    assert len(seen[1]) == len(seen[0]) + 2  # + assistant có tool_calls + 1 message tool


def test_trace_has_one_entry_per_step():
    calls = [tc("c1", "calculate", '{"expression": "1+1"}')]
    res, _ = run([resp(tool_calls=calls, finish="tool_calls"), resp("2")])
    assert [t["step"] for t in res["trace"]] == [1, 2]
    assert res["trace"][0]["tool_calls"][0]["name"] == "calculate"
    assert res["tokens_in"] == 20 and res["tokens_out"] == 20

def test_custom_registry_is_used():
    calls = [tc("c1", "ping", "{}")]
    res, seen = run([resp(tool_calls=calls, finish="tool_calls"), resp("xong")],
                    registry={"ping": lambda: "pong"})
    assert seen[1][-1]["content"] == "pong"

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK  ", name)