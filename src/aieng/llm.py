import os
import random
import time

import openai
from dotenv import load_dotenv
from openai import OpenAI

load_dotenv()

MODEL = "openai/gpt-oss-20b"

# (USD cho 1 triệu token vào, USD cho 1 triệu token ra)
# Điền số thật từ trang giá của Groq. Để 0.0 nếu chưa biết.
PRICES = {
    "openai/gpt-oss-20b": (0.0, 0.0),
    "openai/gpt-oss-120b": (0.0, 0.0),
    "qwen/qwen3.8-27b": (0.0, 0.0),
}

# max_retries=0: tắt cơ chế tự thử lại của SDK, để wrapper bên dưới nắm quyền
client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
    timeout=60.0,
    max_retries=0,
)


class LLMCallError(Exception):
    """Lỗi tạm thời nhưng đã hết lượt thử, hoặc server bắt chờ quá lâu."""

    def __init__(self, message, attempts, last_error=None, partial=""):
        super().__init__(message)
        self.attempts = attempts
        self.last_error = last_error
        self.partial = partial  # phần text đã nhận được (nếu stream bị ngắt)


def is_retryable(e):
    """Lỗi tạm thời thì thử lại; lỗi của yêu cầu (400, 401, 403, 404...) thì không."""
    if isinstance(e, (openai.APITimeoutError, openai.APIConnectionError)):
        return True
    if isinstance(e, openai.APIStatusError):
        return e.status_code in (408, 409, 429) or e.status_code >= 500
    return False


def retry_after_seconds(e):
    """Đọc header Retry-After (giây) nếu server có gửi."""
    resp = getattr(e, "response", None)
    headers = getattr(resp, "headers", None)
    if not headers:
        return None
    try:
        return float(headers.get("retry-after"))
    except (TypeError, ValueError):
        return None


def _raw_create(**kwargs):
    return client.chat.completions.create(**kwargs)


def create_with_retry(max_attempts=5, base_delay=1.0, max_delay=30.0, **kwargs):
    """Gọi API, thử lại lỗi tạm thời với backoff + jitter. Trả về (response, số lần retry)."""
    last = None
    for attempt in range(1, max_attempts + 1):
        try:
            return _raw_create(**kwargs), attempt - 1
        except Exception as e:
            if not is_retryable(e):
                raise  # lỗi vĩnh viễn: ném nguyên bản, không che
            last = e
            if attempt == max_attempts:
                break

            wait = retry_after_seconds(e)
            if wait is None:
                cap = min(max_delay, base_delay * 2 ** (attempt - 1))
                wait = cap / 2 + random.uniform(0, cap / 2)  # backoff + jitter
            elif wait > max_delay:
                raise LLMCallError(
                    f"Server yêu cầu chờ {wait:.0f}s (lớn hơn {max_delay:.0f}s), không đợi. "
                    f"Thông báo gốc: {str(e)[:200]}",
                    attempt, e,
                ) from e

            print(f"  [retry {attempt}/{max_attempts - 1}] {type(e).__name__}; "
                  f"chờ {wait:.1f}s")
            time.sleep(wait)

    raise LLMCallError(
        f"Hết {max_attempts} lần thử. Lỗi cuối: {type(last).__name__}: {str(last)[:200]}",
        max_attempts, last,
    ) from last


def _cost(model, tokens_in, tokens_out):
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    return (tokens_in / 1_000_000) * price_in + (tokens_out / 1_000_000) * price_out


def chat_llm(messages, model=MODEL, temperature=0.7, max_tokens=1000,
             response_format=None, stop=None, timeout=None, max_attempts=5,
             base_delay=1.0, max_delay=30.0, tools=None, tool_choice=None):
    """Gọi model với danh sách messages đầy đủ. Trả về dict kết quả."""
    kwargs = dict(model=model, messages=messages,
                  temperature=temperature, max_tokens=max_tokens)
    if response_format:
        kwargs["response_format"] = response_format
    if stop:
        kwargs["stop"] = stop
    if timeout:
        kwargs["timeout"] = timeout
    if tools:
        kwargs["tools"] = tools
    if tool_choice:
        kwargs["tool_choice"] = tool_choice

    start = time.time()
    response, retries = create_with_retry(
        max_attempts=max_attempts, base_delay=base_delay, max_delay=max_delay, **kwargs)
    seconds = time.time() - start

    choice = response.choices[0]
    usage = response.usage
    return {
        "text": choice.message.content or "",
        "finish_reason": choice.finish_reason,
        "tokens_in": usage.prompt_tokens,
        "tokens_out": usage.completion_tokens,
        "cost": _cost(model, usage.prompt_tokens, usage.completion_tokens),
        "seconds": seconds,
        "retries": retries,
        "tool_calls": list(choice.message.tool_calls or []),
        "message": choice.message,
    }


def call_llm(user, system=None, model=MODEL, temperature=1.0,
             max_tokens=1000, stop=None, verbose=True, **kwargs):
    """Gọi một câu hỏi đơn (có thể kèm system prompt)."""
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    result = chat_llm(messages, model=model, temperature=temperature,
                      max_tokens=max_tokens, stop=stop, **kwargs)

    if not result["text"].strip():
        print(f"⚠ Trả về rỗng (finish_reason={result['finish_reason']}, "
              f"token ra={result['tokens_out']})")
    if verbose:
        print(result["text"])
        print(f"[{model} | stop={result['finish_reason']} | "
              f"vào={result['tokens_in']} ra={result['tokens_out']} | "
              f"${result['cost']:.6f} | {result['seconds']:.1f}s | "
              f"retry={result['retries']}]")
    return result


def stream_llm(messages, model=MODEL, temperature=0.7, max_tokens=1000,
               on_text=None, max_attempts=5, base_delay=1.0, max_delay=30.0):
    """Gọi dạng streaming. Chỉ thử lại TRƯỚC khi chữ đầu tiên về.

    Nếu đứt giữa chừng, ném LLMCallError có .partial chứa phần đã nhận.
    """
    if on_text is None:
        on_text = lambda t: print(t, end="", flush=True)

    start = time.time()
    stream, retries = create_with_retry(
        max_attempts=max_attempts, base_delay=base_delay, max_delay=max_delay,
        model=model, messages=messages, temperature=temperature,
        max_tokens=max_tokens, stream=True)

    parts, first_token, finish, usage = [], None, None, None
    try:
        for chunk in stream:
            usage = getattr(chunk, "usage", None) or usage
            if not chunk.choices:
                continue
            choice = chunk.choices[0]
            if choice.delta.content:
                if first_token is None:
                    first_token = time.time() - start
                parts.append(choice.delta.content)
                on_text(choice.delta.content)
            if choice.finish_reason:
                finish = choice.finish_reason
    except openai.APIError as e:
        raise LLMCallError(
            f"Stream bị ngắt giữa chừng: {type(e).__name__}", retries + 1, e,
            partial="".join(parts)) from e

    return {
        "text": "".join(parts),
        "finish_reason": finish,
        "first_token_seconds": first_token,
        "seconds": time.time() - start,
        "retries": retries,
        "tokens_in": getattr(usage, "prompt_tokens", None),
        "tokens_out": getattr(usage, "completion_tokens", None),
    }

class EmptyOutputError(Exception):
    """Gọi thành công (HTTP 200) nhưng không có chữ nào dùng được."""


def require_text(result):
    """Ném lỗi rõ ràng nếu đầu ra rỗng, kèm lý do để người gọi quyết định xử lý."""
    if not result["text"].strip():
        raise EmptyOutputError(
            f"Đầu ra rỗng (finish_reason={result['finish_reason']}, "
            f"token ra={result['tokens_out']}). Thường do max_tokens quá thấp "
            f"so với phần suy luận của model."
        )
    return result