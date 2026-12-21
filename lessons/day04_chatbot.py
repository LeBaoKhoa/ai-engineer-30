from aieng.llm import chat_llm

SYSTEM = "Bạn là trợ lý hữu ích, trả lời ngắn gọn bằng tiếng Việt."


def new_history():
    return [{"role": "system", "content": SYSTEM}]


history = new_history()
total_in = total_out = 0

print("Chatbot sẵn sàng. Lệnh: /reset (xóa lịch sử), /history (xem), /quit (thoát)")

while True:
    try:
        user = input("\nBạn: ").strip()
    except (EOFError, KeyboardInterrupt):
        print("\nTạm biệt!")
        break

    if not user:
        continue
    if user == "/quit":
        break
    if user == "/reset":
        history = new_history()
        total_in = total_out = 0
        print("(đã xóa lịch sử)")
        continue
    if user == "/history":
        for i, m in enumerate(history):
            print(f"{i}. [{m['role']}] {m['content'][:80]}")
        continue

    history.append({"role": "user", "content": user})
    try:
        r = chat_llm(history)
    except Exception as e:
        print("Lỗi gọi API:", e)
        history.pop()  # bỏ lượt user vừa thêm để lịch sử không bị lệch
        continue

    if not r["text"].strip():
        print(f"⚠ Model trả về rỗng (finish_reason={r['finish_reason']}). "
              "Thử hỏi lại hoặc tăng max_tokens.")
        history.pop()
        continue

    history.append({"role": "assistant", "content": r["text"]})
    total_in += r["tokens_in"]
    total_out += r["tokens_out"]

    print(f"\nBot: {r['text']}")
    print(f"[{len(history)} messages | token vào lượt này={r['tokens_in']} | "
          f"tổng vào={total_in} ra={total_out}]")