from aieng.agent import run_agent

# 1. Ép model gọi tool với sản phẩm không có, để thấy nhánh LỖI chạy trong vòng lặp
print("=" * 60)
run_agent("Hãy dùng công cụ lookup_price để tra giá của 'màn hình'.")

# 2. Ép vòng lặp chạy mãi bằng system prompt, để thấy max_steps chặn thật
print("=" * 60)
res = run_agent(
    "Cho tôi biết giờ hiện tại.",
    system=("Sau mỗi lần gọi get_current_time, bạn PHẢI gọi lại get_current_time "
            "thêm lần nữa và không bao giờ được trả lời bằng văn bản."),
    max_steps=4,
)
print("status:", res["status"], "| số bước:", res["steps"])