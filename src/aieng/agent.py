import time

from aieng.llm import chat_llm
from aieng.tools import TOOLS, run_tool, assistant_message

DEFAULT_SYSTEM = ("Bạn là trợ lý trả lời bằng tiếng Việt. Dùng tool khi cần dữ liệu "
                  "hoặc phép tính chính xác. Khi đã đủ thông tin thì trả lời người "
                  "dùng ngay, không gọi thêm tool.")


def _short(text, n=120):
    text = str(text).replace("\n", " ")
    return text if len(text) <= n else text[:n] + "…"


def run_agent(question, system=DEFAULT_SYSTEM, tools=TOOLS, max_steps=8,
              max_tokens=2000, token_budget=30000, temperature=0, log=print,
              registry=None):
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": question}]
    trace, total_in, total_out = [], 0, 0
    status, answer = "max_steps", ""

    for step in range(1, max_steps + 1):
        r = chat_llm(messages, tools=tools, temperature=temperature, max_tokens=max_tokens)
        total_in += r["tokens_in"]
        total_out += r["tokens_out"]
        entry = {"step": step, "finish": r["finish_reason"], "tokens_in": r["tokens_in"],
                 "tokens_out": r["tokens_out"], "seconds": round(r["seconds"], 1),
                 "tool_calls": []}
        trace.append(entry)
        log(f"[bước {step}] finish={r['finish_reason']} | token vào={r['tokens_in']} "
            f"ra={r['tokens_out']} | {r['seconds']:.1f}s | số tool call={len(r['tool_calls'])}")

        if not r["tool_calls"]:                    # dừng 1: model trả lời xong
            answer = r["text"]
            if r["finish_reason"] == "length":
                status = "truncated"
            elif not answer.strip():
                status = "empty"
            else:
                status = "done"
            break

        if total_in + total_out > token_budget:    # dừng 2: hết ngân sách token
            status = "token_budget"
            break

        messages.append(assistant_message(r))
        for tc in r["tool_calls"]:
            t0 = time.time()
            result = run_tool(tc.function.name, tc.function.arguments, registry)
            entry["tool_calls"].append({
                "name": tc.function.name, "arguments": tc.function.arguments,
                "result": result, "error": result.startswith("LỖI"),
                "seconds": round(time.time() - t0, 3)})
            log(f"    → {tc.function.name}({_short(tc.function.arguments)}) = {_short(result)}")
            messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})
    # dừng 3: hết max_steps (status mặc định "max_steps")

    log(f"[kết thúc] status={status} | số bước={len(trace)} | "
        f"tổng token vào={total_in} ra={total_out}")
    return {"status": status, "answer": answer, "steps": len(trace),
            "tokens_in": total_in, "tokens_out": total_out,
            "trace": trace, "messages": messages}