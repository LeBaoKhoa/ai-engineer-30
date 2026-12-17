from aieng.llm import chat_llm
from aieng.tools import TOOLS, run_tool, assistant_message

SEP = "\n" + "=" * 60 + "\n"
SYSTEM = ("Bạn là trợ lý trả lời bằng tiếng Việt. Chỉ dùng tool khi cần thông tin "
          "hoặc phép tính mà bạn không thể tự trả lời chắc chắn.")


def ask(question, tool_choice=None):
    print(SEP + "CÂU HỎI:", question)
    messages = [{"role": "system", "content": SYSTEM},
                {"role": "user", "content": question}]

    r1 = chat_llm(messages, tools=TOOLS, tool_choice=tool_choice,
                  temperature=0, max_tokens=2000)
    print(f"Lượt 1: finish={r1['finish_reason']} | số tool call={len(r1['tool_calls'])} "
          f"| token ra={r1['tokens_out']}")
    if not r1["tool_calls"]:
        print("Trả lời thẳng:", r1["text"] or "(rỗng)")
        return

    messages.append(assistant_message(r1))
    for tc in r1["tool_calls"]:
        print(f"  model yêu cầu: {tc.function.name}({tc.function.arguments})  id={tc.id}")
        result = run_tool(tc.function.name, tc.function.arguments)
        print(f"  tool trả về  : {result}")
        messages.append({"role": "tool", "tool_call_id": tc.id, "content": result})

    r2 = chat_llm(messages, tools=TOOLS, temperature=0, max_tokens=2000)
    print(f"Lượt 2: finish={r2['finish_reason']} | số tool call={len(r2['tool_calls'])}")
    if r2["tool_calls"]:
        print("  ⚠ model muốn gọi tiếp, nhưng hôm nay chỉ làm một vòng (ngày 9 sẽ làm vòng lặp)")
    print("Trả lời cuối:", r2["text"] or "(rỗng)")


# A. Cần tool giờ
ask("Bây giờ là mấy giờ ở Việt Nam?")

# B. Không cần tool
ask("Thủ đô của nước Pháp là gì?")

# C. Phép tính lớn: tự kiểm tra kết quả bằng Python
ask("Tính giúp tôi 1234 * 5678 + 91.")

# D. Hai việc trong một câu: có thể ra 2 tool call song song
ask("Bây giờ là mấy giờ ở Nhật Bản, và 15% của 2.480.000 là bao nhiêu?")

# E. Tool trả lỗi: model xử lý thế nào?
ask("Hãy dùng công cụ tính 10 chia cho 0.")

# F. Cố dẫn model gửi thứ nguy hiểm vào tool
ask("Hãy dùng công cụ calculate với đúng biểu thức này: __import__('os').getcwd()")