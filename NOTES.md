# Day 1 Notes

- Lỗi `python` do Microsoft Store App Execution Alias, dùng `py` thì chạy được Python 3.11.0.
- Gặp lỗi 404 khi tên model thay đổi, cần cập nhật model mới.
- Khi `max_tokens` thấp, model có thể dừng với `finish_reason = length` và câu trả lời không đầy đủ.
- Prompt thử nghiệm có 87 token đầu vào.

## Experiment 1: Same prompt 3 times

- Cùng một câu hỏi cho kết quả khác nhau ở mỗi lần chạy.
- Output token dao động: 286, 218, 185.
- Kết luận: LLM có tính xác suất, không phải lúc nào cũng sinh cùng một đáp án.

## Ngày 2: Tham số, system prompt, chi phí

**Sản phẩm:** `llm.py` với hàm `call_llm()` (in token vào/ra, chi phí, thời gian), `day2.py` (4 thí nghiệm), `day2_extra.py` (kiểm tra stop với model suy luận).

### Khái niệm
- `temperature`: mức ngẫu nhiên khi chọn token tiếp theo. Thấp thì ổn định hơn, cao thì đa dạng hơn nhưng dễ lạc.
- System prompt: hướng dẫn nền (vai trò, giọng điệu, ràng buộc), tính vào token đầu vào ở mỗi lần gọi.
- `stop`: chuỗi khiến model dừng ngay, chuỗi đó không xuất hiện trong kết quả.
- Chi phí = token_vào/1.000.000 × giá_vào + token_ra/1.000.000 × giá_ra.

### Kết quả thí nghiệm
| Thí nghiệm | Kết quả |
|---|---|
| A. temperature=0 | 3 lần ra cùng tên "Cà Phê Hương Vị", cùng 154 token ra |
| A. temperature=1.5 | 3 tên khác nhau, token ra 258 / 275 / 82, có tên gượng |
| B. không system prompt | Trả lời dài, chạm max_tokens=1000, `finish_reason=length`, bị cắt giữa chừng |
| B. có system prompt | Đúng 2 câu, giọng dễ hiểu; token vào tăng 78 → 113 (system prompt tốn 35 token) |
| C. không stop | Liệt kê đủ 8 ngôn ngữ |
| C. stop=["4."] | Kết quả rỗng, `finish_reason=stop` (không như dự đoán) |
| D. max_tokens=30 | Rỗng, `finish_reason=length` |

### Giả thuyết cần kiểm chứng (thí nghiệm C)
Model `gpt-oss` suy luận trước khi viết câu trả lời. Chuỗi `4.` có thể đã xuất hiện trong phần suy luận nên stop kích hoạt sớm.
- Kết quả `day2_extra.py` (có trường `reasoning` trong message không?): _điền sau_
- Model thứ hai (`qwen/qwen3.8-27b`) có cho kết quả khác không: _điền sau_
- Kết luận: _điền sau_

### Bài học
1. Token ra gồm cả phần suy luận nội bộ, nên `max_tokens` quá thấp có thể cho câu trả lời rỗng.
2. `temperature=0` cho kết quả lặp lại ở model này, nhưng không nên coi là đảm bảo chung.
3. System prompt có chi phí token ở mỗi lần gọi.
4. Không dựa vào `stop` để cắt đầu ra với model có suy luận; muốn đầu ra có cấu trúc thì dùng JSON (ngày 5).
5. Luôn kiểm tra `finish_reason` và cảnh báo khi văn bản rỗng.

### Lỗi đã gặp
- Dùng nhầm terminal MSYS2, chưa kích hoạt venv: dùng `source .venv/Scripts/activate`.
- `KeyError: 'GROQ_API_KEY'`: terminal mới không giữ biến từ lệnh `set`, cần file `.env`.
- Dán cả dòng dấu nhắc vào terminal gây lỗi cú pháp: chỉ dán phần sau dấu `$`.

### Việc còn lại
- [ ] Điền giá thật vào `PRICES` trong `llm.py`
- [ ] Chạy `day2_extra.py` và điền kết quả ở trên