from aieng.llm import call_llm

SEP = "\n" + "=" * 60 + "\n"

# --- Thí nghiệm A: temperature ---
print(SEP + "A. temperature=0 (3 lần)")
for _ in range(3):
    call_llm("Đặt tên cho một quán cà phê, chỉ trả về đúng một cái tên.",
             temperature=0)

print(SEP + "A. temperature=1.5 (3 lần)")
for _ in range(3):
    call_llm("Đặt tên cho một quán cà phê, chỉ trả về đúng một cái tên.",
             temperature=1.5)

# --- Thí nghiệm B: system prompt ---
print(SEP + "B. Không có system prompt")
call_llm("Giải thích API là gì.")

print(SEP + "B. Có system prompt")
call_llm(
    "Giải thích API là gì.",
    system="Bạn là giáo viên dạy trẻ 10 tuổi. Trả lời tối đa 2 câu, "
           "dùng ví dụ đời thường, không dùng thuật ngữ.",
)

# --- Thí nghiệm C: stop sequence ---
print(SEP + "C. Không có stop")
call_llm("Liệt kê 8 ngôn ngữ lập trình, đánh số 1. 2. 3. mỗi dòng một mục.")

print(SEP + "C. stop=['4.']")
call_llm("Liệt kê 8 ngôn ngữ lập trình, đánh số 1. 2. 3. mỗi dòng một mục.",
         stop=["4."])

# --- Thí nghiệm D: max_tokens thấp ---
print(SEP + "D. max_tokens=30")
call_llm("Viết một đoạn văn ngắn về lập trình.", max_tokens=30)