from unittest.mock import patch

from aieng.extract import extract, ExtractionError, clean_json_text, Ticket

GOOD = ('{"category":"billing","priority":"high","order_ids":["4521"],'
        '"amount_vnd":350000,"summary":"Bị trừ tiền hai lần","needs_human":true}')


def fake_llm(replies, seen=None):
    """Trả lần lượt các câu trả lời định sẵn thay cho model thật."""
    it = iter(replies)

    def _f(messages, **kwargs):
        if seen is not None:
            seen.append([m["content"] for m in messages])
        return {"text": next(it), "finish_reason": "stop",
                "tokens_in": 10, "tokens_out": 10, "cost": 0, "seconds": 0}
    return _f


def test_valid_first_try():
    with patch("aieng.extract.chat_llm", fake_llm([GOOD])):
        ticket, info = extract("x")
    assert info["attempts"] == 1 and ticket.category == "billing"
    assert ticket.order_ids == ["4521"]


def test_retry_after_non_json():
    with patch("aieng.extract.chat_llm", fake_llm(["đây không phải json", GOOD])):
        ticket, info = extract("x")
    assert info["attempts"] == 2 and len(info["errors"]) == 1


def test_retry_after_wrong_enum():
    bad = GOOD.replace('"billing"', '"refund"')
    with patch("aieng.extract.chat_llm", fake_llm([bad, GOOD])):
        ticket, info = extract("x")
    assert info["attempts"] == 2 and ticket.category == "billing"


def test_retry_after_order_ids_as_string():
    bad = GOOD.replace('["4521"]', '"4521"')  # chuỗi thay vì danh sách
    with patch("aieng.extract.chat_llm", fake_llm([bad, GOOD])):
        ticket, info = extract("x")
    assert info["attempts"] == 2 and ticket.order_ids == ["4521"]


def test_unclear_is_valid_category():
    unclear = ('{"category":"unclear","priority":"low","order_ids":[],'
               '"amount_vnd":null,"summary":"Tin nhắn quá ngắn","needs_human":false}')
    with patch("aieng.extract.chat_llm", fake_llm([unclear])):
        ticket, info = extract("ok")
    assert info["attempts"] == 1 and ticket.category == "unclear"


def test_retry_after_empty_output():
    with patch("aieng.extract.chat_llm", fake_llm(["", GOOD])):
        ticket, info = extract("x")
    assert info["attempts"] == 2


def test_fenced_json_is_accepted():
    text = "Đây là kết quả:\n```json\n" + GOOD + "\n```"
    assert clean_json_text(text) == GOOD
    Ticket.model_validate_json(clean_json_text(text))  # phải parse được


def test_gives_up_after_max_retries():
    with patch("aieng.extract.chat_llm", fake_llm(["xấu", "xấu", "xấu"])):
        try:
            extract("x", max_retries=2)
            assert False, "đáng lẽ phải ném ExtractionError"
        except ExtractionError:
            pass


def test_error_is_sent_back_to_model():
    seen = []
    with patch("aieng.extract.chat_llm", fake_llm(["xấu", GOOD], seen)):
        extract("x")
    assert "không hợp lệ" in seen[1][-1]  # lượt retry có kèm thông báo lỗi


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK  ", name)