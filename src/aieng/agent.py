import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

import openai

from aieng.llm import LLMCallError, chat_llm
from aieng.context import ContextTooLargeError
from aieng.tools import TOOLS, run_tool, assistant_message
from aieng.structured import failed_generation

DEFAULT_SYSTEM = ("Bạn là trợ lý trả lời bằng tiếng Việt. Dùng tool khi cần dữ liệu "
                  "hoặc phép tính chính xác. Khi đã đủ thông tin thì trả lời người "
                  "dùng ngay, không gọi thêm tool.")

WRAP_UP_PROMPT = ("Bạn phải dừng tại đây (lý do: {reason}). Không gọi thêm tool. "
                  "Hãy báo cáo ngắn gọn bằng tiếng Việt: đã làm được gì, còn dang dở gì, "
                  "và nói rõ rằng nhiệm vụ CHƯA hoàn thành.")
GEN_RETRY_NUDGE = ("[hệ thống] Lần gọi tool trước bị lỗi định dạng và không phân tích được. "
                   "Hãy gọi lại đúng định dạng, chỉ dùng đúng các tham số đã khai báo cho tool.")
EMPTY_NUDGE = ("[hệ thống] Bạn chưa trả lời. Hãy tiếp tục nhiệm vụ: gọi tool cần thiết, "
               "hoặc nếu đã xong thì trả lời người dùng.")
WRAP_UP_STATUSES = ("max_steps", "loop", "tool_errors")


def _short(text, n=120):
    text = str(text).replace("\n", " ")
    return text if len(text) <= n else text[:n] + "…"


def _clip(text, n):
    text = str(text)
    return text if len(text) <= n else text[:n] + f"…[cắt, tổng {len(text)} ký tự]"


def _signature(tc):
    """Định danh một lệnh gọi tool: tên + tham số (không phụ thuộc thứ tự khóa)."""
    try:
        args = json.dumps(json.loads(tc.function.arguments or "{}"),
                          sort_keys=True, ensure_ascii=False)
    except (ValueError, TypeError):
        args = str(tc.function.arguments)
    return f"{tc.function.name}:{args}"


def _is_generation_error(e):
    """Lỗi 400 do model sinh ra tool call hoặc JSON mà server không phân tích được."""
    text = str(e).lower()
    return ("parsing failed" in text
            or "tool call validation failed" in text
            or "failed_generation" in text
            or bool(failed_generation(e)))

def _dump_message(m):
    """Dạng văn bản của message thô từ model, để chẩn đoán đầu ra rỗng."""
    try:
        d = m.model_dump()
    except AttributeError:
        d = {"repr": repr(m)}
    return _clip(json.dumps(d, ensure_ascii=False, default=str), 800)

class RunLog:
    """Ghi sự kiện ra file JSONL: mỗi dòng một sự kiện, ghi ngay (append)."""

    def __init__(self, path, run_id):
        self.run_id = run_id
        self.path = Path(path) if path else None
        if self.path is not None:
            try:
                self.path.parent.mkdir(parents=True, exist_ok=True)
            except OSError:
                self.path = None

    def emit(self, event, **fields):
        if self.path is None:
            return
        record = {"ts": datetime.now(timezone.utc).isoformat(timespec="seconds"),
                  "run_id": self.run_id, "event": event, **fields}
        try:
            with open(self.path, "a", encoding="utf-8") as f:
                f.write(json.dumps(record, ensure_ascii=False) + "\n")
        except OSError:
            self.path = None  # log hỏng thì thôi, không làm chết agent


def read_log(path):
    """Đọc file JSONL, bỏ qua dòng trống hoặc dòng hỏng (ví dụ dòng cuối bị ghi dở)."""
    p = Path(path)
    if not p.exists():
        return []
    events = []
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            events.append(json.loads(line))
        except ValueError:
            continue
    return events


def run_agent(question, system=DEFAULT_SYSTEM, tools=TOOLS, max_steps=8,
              max_tokens=2000, token_budget=30000, temperature=0, log=print,
              registry=None, log_path=None, max_repeats=3, max_tool_errors=3,
              max_seconds=None, wrap_up=False, clock=time.monotonic, compress=None,
              llm_options=None, max_gen_retries=2, max_empty_retries=2):
    """Vòng lặp agent. Status: done | max_steps | token_budget | timeout | loop |
    tool_errors | empty | truncated | context_overflow | error. Chỉ 'done' là thành công."""
    if max_repeats < 2:
        raise ValueError("max_repeats phải từ 2 trở lên.")

    run_id = datetime.now().strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]
    rl = RunLog(log_path, run_id)
    messages = [{"role": "system", "content": system},
                {"role": "user", "content": question}]
    trace, total_in, total_out = [], 0, 0
    status, answer, reason, error = "max_steps", "", "", None
    prev_key, streak, error_streak, wrapped = None, 0, 0, False
    empty_streak = 0
    steps_taken = 0
    started = clock()

    rl.emit("run_start", question=_clip(question, 500), max_steps=max_steps,
            token_budget=token_budget, max_seconds=max_seconds,
            tools=[t["function"]["name"] for t in (tools or [])])
    try:
        for step in range(1, max_steps + 1):
            if max_seconds is not None and clock() - started > max_seconds:
                status, reason = "timeout", f"Quá {max_seconds}s"
                break
            if compress is not None:
                try:
                    compacted = compress(messages)
                except ContextTooLargeError as e:
                    status, reason = "context_overflow", str(e)[:300]
                    break
                if compacted is not messages:
                    rl.emit("compress", step=step, messages_before=len(messages),
                            messages_after=len(compacted))
                    log(f"[nén ngữ cảnh] {len(messages)} → {len(compacted)} message")
                    messages = compacted

            r = None
            for attempt in range(max_gen_retries + 1):
                try:
                    r = chat_llm(messages, tools=tools,
                                 temperature=min(1.0, temperature + 0.3 * attempt),
                                 max_tokens=max_tokens, **(llm_options or {}))
                    break
                except openai.BadRequestError as e:
                    if _is_generation_error(e):
                        fg = _clip(failed_generation(e), 500)
                        rl.emit("generation_error", step=step, attempt=attempt + 1,
                                error=str(e)[:200], failed_generation=fg)
                        log(f"[lỗi sinh tool call, lần {attempt + 1}] "
                            f"{_short(fg, 150) or str(e)[:150]}")
                        if attempt < max_gen_retries:
                            messages.append({"role": "user", "content": GEN_RETRY_NUDGE})
                            continue
                        error = (f"BadRequestError: không phân tích được đầu ra của model sau "
                                 f"{attempt + 1} lần. failed_generation={_short(fg, 200)}")
                    else:
                        error = f"{type(e).__name__}: {str(e)[:300]}"
                    status, reason = "error", error
                    break
                except (LLMCallError, openai.APIError) as e:
                    status = "error"
                    error = f"{type(e).__name__}: {str(e)[:300]}"
                    reason = error
                    break
            if r is None:
                break

            total_in += r["tokens_in"]
            total_out += r["tokens_out"]
            entry = {"step": step, "finish": r["finish_reason"],
                     "tokens_in": r["tokens_in"], "tokens_out": r["tokens_out"],
                     "seconds": round(r["seconds"], 1), "tool_calls": []}
            trace.append(entry)
            log(f"[bước {step}] finish={r['finish_reason']} | token vào={r['tokens_in']} "
                f"ra={r['tokens_out']} | {r['seconds']:.1f}s | số tool call={len(r['tool_calls'])}")
            rl.emit("model", step=step, finish=r["finish_reason"],
                    tokens_in=r["tokens_in"], tokens_out=r["tokens_out"],
                    seconds=round(r["seconds"], 1), tool_calls=len(r["tool_calls"]),
                    text=_clip(r["text"], 300))

            if not r["tool_calls"]:                      # dừng 1: model trả lời xong
                answer = r["text"]
                if r["finish_reason"] == "length":
                    status, reason = "truncated", "Câu trả lời bị cắt (finish_reason=length)"
                elif not answer.strip():
                    rl.emit("empty_output", step=step, finish=r["finish_reason"],
                            tokens_out=r["tokens_out"], message=_dump_message(r["message"]))
                    empty_streak += 1
                    if empty_streak <= max_empty_retries and step < max_steps:
                        log(f"[đầu ra rỗng, nhắc lại lần {empty_streak}]")
                        messages.append({"role": "user", "content": EMPTY_NUDGE})
                        continue
                    status, reason = "empty", "Model trả lời rỗng"
                else:
                    status = "done"
                break
            empty_streak = 0

            if total_in + total_out > token_budget:      # dừng 2: hết ngân sách token
                status = "token_budget"
                reason = f"Vượt {token_budget} token"
                break

            key = " | ".join(sorted(_signature(tc) for tc in r["tool_calls"]))
            streak = streak + 1 if key == prev_key else 1
            prev_key = key
            if streak >= max_repeats:                    # dừng 3: lặp, chặn trước khi chạy
                status = "loop"
                reason = f"Gọi giống hệt {streak} lần liên tiếp (lần cuối bị chặn): {_short(key, 100)}"
                break

            messages.append(assistant_message(r))
            for tc in r["tool_calls"]:
                t0 = time.time()
                result = run_tool(tc.function.name, tc.function.arguments, registry)
                is_error = result.startswith("LỖI")
                error_streak = error_streak + 1 if is_error else 0
                seconds = round(time.time() - t0, 3)
                entry["tool_calls"].append({
                    "name": tc.function.name, "arguments": tc.function.arguments,
                    "result": result, "error": is_error, "seconds": seconds})
                log(f"    → {tc.function.name}({_short(tc.function.arguments)}) = {_short(result)}")
                rl.emit("tool", step=step, name=tc.function.name,
                        arguments=_clip(tc.function.arguments, 300),
                        result=_clip(result, 500), error=is_error, seconds=seconds)
                messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

            if error_streak >= max_tool_errors:          # dừng 4: lỗi tool liên tiếp
                status = "tool_errors"
                reason = f"{error_streak} lần gọi tool lỗi liên tiếp"
                break
        # nếu vòng for chạy hết mà không break thì status vẫn là "max_steps"

        if status == "max_steps" and not reason:
            reason = f"Hết {max_steps} bước"
        steps_taken = len(trace)

        if wrap_up and status in WRAP_UP_STATUSES:       # dừng có báo cáo, cấm dùng tool
            messages.append({"role": "user",
                             "content": WRAP_UP_PROMPT.format(reason=reason)})
            try:
                w = chat_llm(messages, tools=tools, tool_choice="none",
                             temperature=temperature, max_tokens=max_tokens,
                             **(llm_options or {}))
                total_in += w["tokens_in"]
                total_out += w["tokens_out"]
                answer = w["text"]
                wrapped = bool(answer.strip())
                trace.append({"step": "wrap_up", "finish": w["finish_reason"],
                              "tokens_in": w["tokens_in"], "tokens_out": w["tokens_out"],
                              "seconds": round(w["seconds"], 1), "tool_calls": []})
                rl.emit("wrap_up", tokens_in=w["tokens_in"], tokens_out=w["tokens_out"],
                        text=_clip(answer, 300))
            except (LLMCallError, openai.APIError) as e:
                error = f"wrap_up thất bại: {type(e).__name__}: {str(e)[:300]}"
    except BaseException as e:   # lỗi lập trình hoặc Ctrl+C: ghi dấu vết rồi ném tiếp, không nuốt
        rl.emit("run_end", status="crashed", reason=f"{type(e).__name__}: {str(e)[:200]}",
                steps=len(trace), tokens_in=total_in, tokens_out=total_out)
        raise

    log(f"[kết thúc] status={status} | lý do={reason or '-'} | số bước={steps_taken} | "
        f"tổng token vào={total_in} ra={total_out}")
    rl.emit("run_end", status=status, reason=reason, steps=steps_taken,
            tokens_in=total_in, tokens_out=total_out, wrapped_up=wrapped,
            error=error, answer=_clip(answer, 300))
    return {"status": status, "answer": answer, "reason": reason, "error": error,
            "steps": steps_taken, "tokens_in": total_in, "tokens_out": total_out,
            "wrapped_up": wrapped, "run_id": run_id,
            "log_path": str(rl.path) if rl.path else None,
            "trace": trace, "messages": messages}