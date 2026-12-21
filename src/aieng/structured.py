import json
import re

import openai
from pydantic import BaseModel

from aieng.llm import chat_llm


class StructuredError(Exception):
    """Hết lượt thử mà vẫn không có kết quả hợp lệ."""


def clean_json_text(raw):
    """Gỡ rào ```json và lời dẫn, giữ lại đoạn từ { đầu tiên đến } cuối cùng."""
    raw = raw.strip()
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw)
    start, end = raw.find("{"), raw.rfind("}")
    if start != -1 and end > start:
        return raw[start:end + 1]
    return raw


def failed_generation(e):
    """Lấy đoạn model đã sinh (nếu API trả về kèm lỗi) để chẩn đoán."""
    body = getattr(e, "body", None)
    if isinstance(body, dict):
        inner = body.get("error")
        if isinstance(inner, dict):
            body = inner
        return str(body.get("failed_generation") or "")
    return ""


def is_json_generation_error(e):
    return "validate json" in str(e).lower() or bool(failed_generation(e))


def structured_call(model_cls, system, user, max_retries=2, temperature=0.0,
                    max_tokens=2000, token_cap=6000, json_mode=True):
    """Trả về (đối tượng model_cls, info). Ném StructuredError nếu hết lượt thử."""
    schema = json.dumps(model_cls.model_json_schema(), ensure_ascii=False)
    full_system = (
        f"{system}\n\nChỉ trả về MỘT đối tượng JSON hợp lệ, không markdown, "
        f"không văn bản nào khác, theo schema:\n{schema}"
    )
    messages = [
        {"role": "system", "content": full_system},
        {"role": "user", "content": user},
    ]
    response_format = {"type": "json_object"} if json_mode else None
    budget = max_tokens
    info = {"attempts": 0, "errors": [], "tokens_in": 0, "tokens_out": 0}

    for _ in range(max_retries + 1):
        info["attempts"] += 1
        try:
            r = chat_llm(messages, temperature=temperature, max_tokens=budget,
                         response_format=response_format)
        except openai.BadRequestError as e:
            if not is_json_generation_error(e):
                raise  # lỗi 400 khác (sai model, sai tham số...): không thử lại
            info["errors"].append(
                f"API từ chối JSON: {str(e)[:150]} | "
                f"failed_generation={failed_generation(e)[:300]!r}"
            )
            response_format = None  # chính JSON mode vừa từ chối, thử lại không dùng nó
            continue

        info["tokens_in"] += r["tokens_in"]
        info["tokens_out"] += r["tokens_out"]
        raw = r["text"]

        if r["finish_reason"] == "length":
            budget = min(budget * 2, token_cap)  # hết token: lần sau cho nhiều hơn, có trần

        try:
            if not raw.strip():
                raise ValueError(
                    f"Đầu ra rỗng (finish_reason={r['finish_reason']}, "
                    f"token ra={r['tokens_out']})"
                )
            return model_cls.model_validate_json(clean_json_text(raw)), info
        except ValueError as e:  # pydantic.ValidationError cũng là ValueError
            msg = str(e)[:500]
            info["errors"].append(msg)
            if raw.strip():  # có nội dung hỏng: đưa lại cho model sửa
                messages.append({"role": "assistant", "content": raw})
                messages.append({
                    "role": "user",
                    "content": f"JSON trên không hợp lệ:\n{msg}\n"
                               "Hãy trả lại JSON đã sửa, chỉ JSON.",
                })
            # rỗng: giữ nguyên messages, chỉ thử lại (với ngân sách lớn hơn nếu bị cắt)

    last = info["errors"][-1] if info["errors"] else "không rõ"
    raise StructuredError(f"Thất bại sau {info['attempts']} lần: {last}")