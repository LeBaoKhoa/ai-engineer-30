import sys
import time

import openai

from aieng import llm
from aieng.llm import chat_llm, stream_llm, LLMCallError

SEP = "\n" + "=" * 60 + "\n"
PROMPT = [{"role": "user",
           "content": "Viết khoảng 150 từ về lợi ích của việc ngủ đủ giấc."}]

# --- A: streaming so với không streaming ---
def fmt(x, spec=".1f"):
    return "không có" if x is None else format(x, spec)


for budget in (1500, 4000):
    print(SEP + f"A1. Không streaming (max_tokens={budget})")
    for _ in range(3):
        r = chat_llm(PROMPT, max_tokens=budget)
        print(f"[tổng {r['seconds']:.1f}s | token ra={r['tokens_out']} | "
              f"finish={r['finish_reason']} | độ dài chữ={len(r['text'])}]")

    print(SEP + f"A2. Streaming (max_tokens={budget})")
    for _ in range(3):
        s = stream_llm(PROMPT, max_tokens=budget, on_text=lambda t: None)
        print(f"[chữ đầu sau {fmt(s['first_token_seconds'])}s | "
              f"tổng {s['seconds']:.1f}s | finish={s['finish_reason']} | "
              f"độ dài chữ={len(s['text'])} | token ra={s['tokens_out']}]")
              
# --- B: timeout cực ngắn => lỗi tạm thời => thử lại rồi báo lỗi rõ ràng ---
print(SEP + "B. Timeout 0.001s (cố tình)")
try:
    chat_llm(PROMPT, timeout=0.001, max_attempts=3, base_delay=0.3)
except LLMCallError as e:
    print("LLMCallError:", e)
    print("Số lần thử:", e.attempts, "| lỗi gốc:", type(e.last_error).__name__)

# --- C: tên model sai => 404, lỗi vĩnh viễn, KHÔNG được thử lại ---
print(SEP + "C. Model không tồn tại")
t0 = time.time()
try:
    chat_llm(PROMPT, model="khong-ton-tai")
except openai.APIStatusError as e:
    print(f"{type(e).__name__} status={e.status_code} sau {time.time() - t0:.1f}s")
except Exception as e:
    print(f"Lỗi khác: {type(e).__name__}: {str(e)[:200]}")

# --- D (tùy chọn): bắn dồn dập để thử kích hoạt 429 ---
if "--burst" in sys.argv:
    print(SEP + "D. Bắn 40 request liên tiếp")
    small = [{"role": "user", "content": "Nói 'ok'."}]
    total_retries, t0 = 0, time.time()
    for i in range(40):
        try:
            r = chat_llm(small, max_tokens=300, max_attempts=6)
            total_retries += r["retries"]
        except LLMCallError as e:
            print(f"  request {i}: thất bại sau {e.attempts} lần: {str(e)[:120]}")
    print(f"Xong sau {time.time() - t0:.0f}s | tổng số lần retry = {total_retries}")