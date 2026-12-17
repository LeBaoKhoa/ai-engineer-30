import tempfile
from pathlib import Path
from unittest.mock import patch

import openai
from pydantic import BaseModel

from aieng.cli import analyze
from aieng.structured import structured_call, StructuredError


class Tiny(BaseModel):
    name: str
    n: int


GOOD = '{"name": "a", "n": 1}'


class FakeBadRequest(openai.BadRequestError):
    """Giả lập lỗi 400 mà không cần dựng response HTTP thật."""
    def __init__(self, message, body=None):
        Exception.__init__(self, message)
        self.message = message
        self.body = body
        self.status_code = 400


def fake(items, calls=None):
    """Mỗi phần tử: chuỗi, (chuỗi, finish_reason), hoặc Exception để ném ra."""
    it = iter(items)

    def _f(messages, **kwargs):
        if calls is not None:
            calls.append({"messages": [dict(m) for m in messages], **kwargs})
        item = next(it)
        if isinstance(item, Exception):
            raise item
        text, finish = item if isinstance(item, tuple) else (item, "stop")
        return {"text": text, "finish_reason": finish, "tokens_in": 10,
                "tokens_out": 10, "cost": 0, "seconds": 0}
    return _f


def run(items, calls=None, **kw):
    with patch("aieng.structured.chat_llm", fake(items, calls)):
        return structured_call(Tiny, "sys", "user", **kw)


def test_valid_first_try():
    obj, info = run([GOOD])
    assert info["attempts"] == 1 and obj.n == 1


def test_retry_after_invalid_json_sends_error_back():
    calls = []
    obj, info = run(["xấu", GOOD], calls)
    assert info["attempts"] == 2
    assert len(calls[1]["messages"]) == len(calls[0]["messages"]) + 2
    assert "không hợp lệ" in calls[1]["messages"][-1]["content"]


def test_empty_output_doubles_budget_and_keeps_messages():
    calls = []
    obj, info = run([("", "length"), GOOD], calls, max_tokens=1000)
    assert calls[1]["max_tokens"] == 2000
    assert len(calls[1]["messages"]) == len(calls[0]["messages"])


def test_truncated_json_doubles_budget():
    calls = []
    obj, info = run([('{"name": "a', "length"), GOOD], calls, max_tokens=1000)
    assert info["attempts"] == 2 and calls[1]["max_tokens"] == 2000


def test_budget_is_capped():
    calls = []
    try:
        run([("", "length")] * 3, calls, max_tokens=1000, token_cap=1500)
        assert False, "đáng lẽ phải ném StructuredError"
    except StructuredError:
        pass
    assert [c["max_tokens"] for c in calls] == [1000, 1500, 1500]


def test_json_rejection_falls_back_to_no_json_mode():
    err = FakeBadRequest("Error code: 400 - Failed to validate JSON.",
                         body={"error": {"failed_generation": '{"name": '}})
    calls = []
    obj, info = run([err, GOOD], calls)
    assert calls[0]["response_format"] == {"type": "json_object"}
    assert calls[1]["response_format"] is None
    assert "failed_generation" in info["errors"][0]


def test_other_400_not_retried():
    err = FakeBadRequest("Error code: 400 - The model does not exist.")
    calls = []
    try:
        run([err, GOOD], calls)
        assert False, "đáng lẽ phải ném lỗi 400"
    except openai.BadRequestError:
        pass
    assert len(calls) == 1


def test_gives_up_after_max_retries():
    try:
        run(["xấu", "xấu", "xấu"], max_retries=2)
        assert False, "đáng lẽ phải ném StructuredError"
    except StructuredError:
        pass


def test_read_text_truncates_and_reports():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.txt"
        p.write_text("x" * 100, encoding="utf-8")
        text, truncated, total = analyze.read_text(p, 40)
    assert len(text) == 40 and truncated and total == 100


def test_read_text_empty_file():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.txt"
        p.write_text("  \n", encoding="utf-8")
        try:
            analyze.read_text(p, 100)
            assert False, "đáng lẽ phải ném ValueError"
        except ValueError:
            pass


def test_read_text_missing_file():
    try:
        analyze.read_text("khong_co_file.txt", 100)
        assert False, "đáng lẽ phải ném FileNotFoundError"
    except FileNotFoundError:
        pass


def test_read_text_non_utf8():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.txt"
        p.write_bytes(b"\xff\xfe\x00bad")
        try:
            analyze.read_text(p, 100)
            assert False, "đáng lẽ phải ném ValueError"
        except ValueError:
            pass


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK  ", name)