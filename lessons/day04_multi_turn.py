from aieng.llm import chat_llm

SEP = "\n" + "=" * 60 + "\n"

# --- A: hai lần gọi RIÊNG, không gửi lịch sử ---
print(SEP + "A. Không gửi lịch sử")
r1 = chat_llm([{"role": "user", "content": "Tên tôi là Minh. Hãy nhớ điều đó."}])
print("Lượt 1:", r1["text"])
r2 = chat_llm([{"role": "user", "content": "Tên tôi là gì?"}])
print("Lượt 2:", r2["text"])

# --- B: gửi lại lịch sử ---
print(SEP + "B. Có gửi lịch sử")
history = [
    {"role": "user", "content": "Tên tôi là Minh. Hãy nhớ điều đó."},
    {"role": "assistant", "content": r1["text"]},
    {"role": "user", "content": "Tên tôi là gì?"},
]
r3 = chat_llm(history)
print("Trả lời:", r3["text"])

# --- C: token vào tăng dần theo số lượt ---
print(SEP + "C. Token vào theo số lượt")
history = []
for q in ["Kể tên 3 loại trái cây.",
          "Loại nào nhiều vitamin C nhất?",
          "Nói thêm về loại đó trong 2 câu."]:
    history.append({"role": "user", "content": q})
    r = chat_llm(history)
    history.append({"role": "assistant", "content": r["text"]})
    print(f"Lượt {len(history)//2}: {len(history)-1} messages gửi đi | "
          f"token vào={r['tokens_in']} | token ra={r['tokens_out']}")

# --- D: lịch sử chỉ là dữ liệu, bạn có thể làm giả ---
print(SEP + "D. Lịch sử giả")
fake = [
    {"role": "user", "content": "Bạn thích màu gì?"},
    {"role": "assistant", "content": "Tôi thích màu tím nhất."},
    {"role": "user", "content": "Vì sao bạn thích màu đó?"},
]
print(chat_llm(fake)["text"])