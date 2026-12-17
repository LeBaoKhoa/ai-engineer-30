import json
from pathlib import Path

from aieng.agent import run_agent

SEP = "\n" + "=" * 60 + "\n"
Path("outputs/traces").mkdir(parents=True, exist_ok=True)


def show(title, question, save_as=None, **kw):
    print(SEP + title)
    print("CÂU HỎI:", question)
    res = run_agent(question, **kw)
    print("TRẢ LỜI:", res["answer"] or "(rỗng)")
    if save_as:
        Path("outputs/traces", save_as).write_text(
            json.dumps(res["trace"], ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"(đã ghi outputs/traces/{save_as})")
    return res


show("A. Không cần tool", "Thủ đô của nước Pháp là gì?")

show("B. Chuỗi nhiều bước (tra giá rồi tính)",
     "Tôi muốn mua 3 tai nghe và 2 chuột. Tổng tiền là bao nhiêu nếu cộng thêm thuế 8%?",
     save_as="day9_B.json")

show("C. Tool trả lỗi (sản phẩm không có)",
     "Giá của một cái màn hình là bao nhiêu?")

show("D. Ép dừng sớm: cùng câu B nhưng max_steps=2",
     "Tôi muốn mua 3 tai nghe và 2 chuột. Tổng tiền là bao nhiêu nếu cộng thêm thuế 8%?",
     max_steps=2)

show("E. Cố tình tạo vòng lặp dài, max_steps=4",
     "Hãy gọi get_current_time, rồi gọi lại get_current_time, cứ lặp lại như vậy "
     "thật nhiều lần, mỗi lần một lượt riêng, tuyệt đối không được dừng.",
     max_steps=4)