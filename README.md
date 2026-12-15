# analyze: phân tích file văn bản bằng LLM

Đọc một file văn bản UTF-8 và xuất JSON gồm tóm tắt, chủ đề và mức độ quan trọng.

## Cài đặt
    python -m venv .venv
    source .venv/Scripts/activate        # Windows (bash); cmd: .venv\Scripts\activate
    pip install openai python-dotenv

Tạo file `.env` (không commit) chứa: `GROQ_API_KEY=...`

## Dùng
    python analyze.py samples/urgent.txt
    python analyze.py notes.txt --out ket_qua.json
    python analyze.py dai.txt --max-chars 8000 --temp 0

## Đầu ra (ví dụ định dạng)
    {
      "file": "...",
      "result": {
        "summary": "...",
        "topics": ["...", "..."],
        "importance": "low | medium | high",
        "importance_reason": "..."
      },
      "meta": { "model": "...", "truncated": false, "attempts": 1,
                "tokens_in": 0, "tokens_out": 0, "seconds": 0.0 }
    }

Mức độ quan trọng:
- high: yêu cầu hành động trước một hạn cụ thể, hoặc có hệ quả về tiền, pháp lý, an toàn
- medium: có thông tin hữu ích hoặc việc cần làm nhưng không gấp
- low: thông báo chung, quảng cáo, trò chuyện

## Hành vi cần biết
- File dài hơn `--max-chars` bị cắt, `meta.truncated = true` và có cảnh báo ở stderr.
- Kết quả ra stdout, lỗi ra stderr. Mã thoát: 0 thành công, 1 lỗi đầu vào, 2 lỗi xử lý/API.
- Cùng một file có thể cho tóm tắt và chủ đề khác nhau giữa các lần chạy; `--temp 0` giảm nhưng không loại bỏ điều này.
- Nội dung file được coi là dữ liệu, nhưng prompt injection chưa được loại bỏ hoàn toàn.

## Kiểm thử
    python test_structured.py