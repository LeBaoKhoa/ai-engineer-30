import os
import time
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

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)


def call_llm(user, system=None, model=MODEL, temperature=1.0,
             max_tokens=1000, stop=None, verbose=True):
    messages = []
    if system:
        messages.append({"role": "system", "content": system})
    messages.append({"role": "user", "content": user})

    start = time.time()
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        stop=stop,
    )
    seconds = time.time() - start

    choice = response.choices[0]
    usage = response.usage
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    cost = (usage.prompt_tokens / 1_000_000) * price_in \
         + (usage.completion_tokens / 1_000_000) * price_out

    result = {
        "text": choice.message.content or "",
        "finish_reason": choice.finish_reason,
        "tokens_in": usage.prompt_tokens,
        "tokens_out": usage.completion_tokens,
        "cost": cost,
        "seconds": seconds,
    }

    if verbose:
        print(result["text"])
        print(
            f"[{model} | stop={result['finish_reason']} | "
            f"vào={result['tokens_in']} ra={result['tokens_out']} | "
            f"${cost:.6f} | {seconds:.1f}s]"
        )
    return result

def chat_llm(messages, model=MODEL, temperature=0.7, max_tokens=1000,
             response_format=None):
    """Gọi model với danh sách messages đầy đủ. Trả về dict như call_llm."""
    kwargs = {}
    if response_format:
        kwargs["response_format"] = response_format

    start = time.time()
    response = client.chat.completions.create(
        model=model,
        messages=messages,
        temperature=temperature,
        max_tokens=max_tokens,
        **kwargs,
    )
    seconds = time.time() - start

    choice = response.choices[0]
    usage = response.usage
    price_in, price_out = PRICES.get(model, (0.0, 0.0))
    cost = (usage.prompt_tokens / 1_000_000) * price_in \
         + (usage.completion_tokens / 1_000_000) * price_out

    return {
        "text": choice.message.content or "",
        "finish_reason": choice.finish_reason,
        "tokens_in": usage.prompt_tokens,
        "tokens_out": usage.completion_tokens,
        "cost": cost,
        "seconds": seconds,
    }