# Day 1 Notes

- Lỗi `python` do Microsoft Store App Execution Alias, dùng `py` thì chạy được Python 3.11.0.
- Gặp lỗi 404 khi tên model thay đổi, cần cập nhật model mới.
- Khi `max_tokens` thấp, model có thể dừng với `finish_reason = length` và câu trả lời không đầy đủ.
- Prompt thử nghiệm có 87 token đầu vào.

## Experiment 1: Same prompt 3 times

- Cùng một câu hỏi cho kết quả khác nhau ở mỗi lần chạy.
- Output token dao động: 286, 218, 185.
- Kết luận: LLM có tính xác suất, không phải lúc nào cũng sinh cùng một đáp án.