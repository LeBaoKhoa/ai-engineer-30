from types import SimpleNamespace
from unittest.mock import patch

import openai

from aieng import llm


class FakeResp:
    def __init__(self, headers):
        self.headers = headers


def make_err(cls, message="lỗi giả", status=None, headers=None):
    """Tạo lỗi openai mà không cần dựng response HTTP thật."""
    e = cls.__new__(cls)
    Exception.__init__(e, message)
    e.message = message
    e.status_code = status
    e.body = None
    e.response = FakeResp(headers) if headers is not None else None
    return e


def ok_response():
    msg = SimpleNamespace(content="xin chào", tool_calls=None)
    choice = SimpleNamespace(message=msg, finish_reason="stop")
    usage = SimpleNamespace(prompt_tokens=5, completion_tokens=7)
    return SimpleNamespace(choices=[choice], usage=usage)


def run(side_effect, **kw):
    """Chạy create_with_retry với chuỗi kết quả giả; trả (kết quả, số lần gọi, danh sách sleep)."""
    sleeps = []
    calls = []

    def fake_create(**kwargs):
        calls.append(kwargs)
        item = side_effect[len(calls) - 1]
        if isinstance(item, Exception):
            raise item
        return item

    with patch("aieng.llm._raw_create", fake_create), \
         patch("aieng.llm.time.sleep", lambda s: sleeps.append(s)), \
         patch("aieng.llm.random.uniform", lambda a, b: 0):
        try:
            res = llm.create_with_retry(model="m", messages=[], **kw)
        except Exception as e:
            res = e
    return res, len(calls), sleeps


def test_success_first_try():
    (resp, retries), calls, sleeps = run([ok_response()])
    assert retries == 0 and calls == 1 and sleeps == []


def test_retry_after_429_then_success():
    err = make_err(openai.RateLimitError, status=429, headers={})
    (resp, retries), calls, sleeps = run([err, ok_response()])
    assert retries == 1 and calls == 2 and len(sleeps) == 1


def test_retry_after_timeout_then_success():
    err = make_err(openai.APITimeoutError)
    (resp, retries), calls, sleeps = run([err, ok_response()])
    assert retries == 1 and calls == 2


def test_respects_retry_after_header():
    err = make_err(openai.RateLimitError, status=429, headers={"retry-after": "2"})
    _, _, sleeps = run([err, ok_response()])
    assert sleeps == [2.0]


def test_long_retry_after_fails_fast():
    err = make_err(openai.RateLimitError, status=429, headers={"retry-after": "3600"})
    res, calls, sleeps = run([err, ok_response()], max_delay=30)
    assert isinstance(res, llm.LLMCallError) and calls == 1 and sleeps == []


def test_gives_up_after_max_attempts():
    errs = [make_err(openai.InternalServerError, status=500) for _ in range(5)]
    res, calls, sleeps = run(errs, max_attempts=5)
    assert isinstance(res, llm.LLMCallError) and calls == 5 and len(sleeps) == 4


def test_backoff_grows():
    errs = [make_err(openai.InternalServerError, status=500) for _ in range(5)]
    _, _, sleeps = run(errs, max_attempts=5, base_delay=1.0, max_delay=30.0)
    assert sleeps == [0.5, 1.0, 2.0, 4.0]  # jitter bị ép về 0 nên chỉ còn nửa mức trần


def test_backoff_is_capped():
    errs = [make_err(openai.InternalServerError, status=500) for _ in range(6)]
    _, _, sleeps = run(errs, max_attempts=6, base_delay=10.0, max_delay=12.0)
    assert max(sleeps) <= 12.0


def test_auth_error_not_retried():
    err = make_err(openai.AuthenticationError, status=401)
    res, calls, sleeps = run([err, ok_response()])
    assert isinstance(res, openai.AuthenticationError) and calls == 1 and sleeps == []


def test_bad_request_raised_unchanged_and_not_retried():
    err = make_err(openai.BadRequestError, status=400)
    res, calls, sleeps = run([err, ok_response()])
    assert res is err and calls == 1


def test_not_found_not_retried():
    err = make_err(openai.NotFoundError, status=404)
    res, calls, _ = run([err, ok_response()])
    assert isinstance(res, openai.NotFoundError) and calls == 1


def test_chat_llm_reports_retries():
    err = make_err(openai.InternalServerError, status=500)
    seq = [err, ok_response()]
    calls = []

    def fake_create(**kwargs):
        calls.append(1)
        item = seq[len(calls) - 1]
        if isinstance(item, Exception):
            raise item
        return item

    with patch("aieng.llm._raw_create", fake_create), patch("aieng.llm.time.sleep", lambda s: None):
        r = llm.chat_llm([{"role": "user", "content": "hi"}])
    assert r["text"] == "xin chào" and r["retries"] == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK  ", name)