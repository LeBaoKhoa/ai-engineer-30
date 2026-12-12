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



ASUS TUF GAMING@DESKTOP-CH726R0 UCRT64 ~/Documents/ai-engineer-30 (feature/day-2-temperature)
$ python day2.py

============================================================
A. temperature=0 (3 lần)
Cà Phê Hương Vị
[openai/gpt-oss-20b | stop=stop | vào=90 ra=154 | $0.000000 | 0.8s]
Cà Phê Hương Vị
[openai/gpt-oss-20b | stop=stop | vào=90 ra=154 | $0.000000 | 0.7s]
Cà Phê Hương Vị
[openai/gpt-oss-20b | stop=stop | vào=90 ra=154 | $0.000000 | 0.7s]

============================================================
A. temperature=1.5 (3 lần)
Café Nơi Đánh Trắng
[openai/gpt-oss-20b | stop=stop | vào=90 ra=258 | $0.000000 | 0.8s]
Cà Phê Trăng
[openai/gpt-oss-20b | stop=stop | vào=90 ra=275 | $0.000000 | 0.8s]
Cà Phê Của Cánh Trời
[openai/gpt-oss-20b | stop=stop | vào=90 ra=82 | $0.000000 | 0.6s]

============================================================
B. Không có system prompt
**API** (Application Programming Interface) là một tập hợp các quy tắc, giao thức và công cụ mà các lập trình viên dùng để xây dựng phần mềm. API cho phép hai (hoặc nhiều) chương trình, hệ thống hoặc thành phần phần mềm “hội nhập” với nhau, giao tiếp và trao đổi dữ liệu mà không cần biết chi tiết cách thực hiện bên trong mỗi phần.

---

## 1. Mô hình hoạt động cơ bản

| Thành phần | Vai trò |
|-----------|---------|
| **Client (Người gọi)** | Gửi yêu cầu tới API. |
| **Server (Người cung cấp)** | Nhận yêu cầu, xử lý và trả kết quả. |
| **API** | Giao diện (địa chỉ, định dạng dữ liệu, các phương thức) mà client và server dùng để giao tiếp. |

### Ví dụ đơn giản
- **Client**: Ứng dụng điện thoại.
- **Server**: Ứng dụng web của nhà cung cấp dịch vụ thời tiết.
- **API**: Địa chỉ URL `/weather?city=HCM`, trả về dữ liệu JSON về thời tiết.

---

## 2. Các loại API phổ biến

| Loại | Đặc điểm | Ứng dụng thường thấy |
|------|----------|------------------------|
| **Web API** (REST, SOAP) | Giao tiếp qua HTTP, dữ liệu thường là JSON hoặc XML. | Kết nối mạng, dịch vụ web, microservices. |
| **Library/API cục bộ** | Được tích hợp sẵn trong ngôn ngữ hoặc thư viện (ví dụ: Java’s java.util, Python’s os). | Xử lý file, quản lý bộ nhớ, thao tác dữ liệu. |
| **Hardware API** | Giao tiếp với thiết bị phần cứng (ví dụ: OpenGL, DirectX). | Phát triển đồ họa, trò chơi. |
| **Database API** | Giao tiếp với cơ sở dữ liệu (ví dụ: JDBC, ODBC). | Truy vấn dữ liệu, thao tác CRUD. |

---

## 3. Lợi ích chính của API

1. **Tách rời (Encapsulation)**  
   - Đầu vào/đầu ra được kiểm soát, nội bộ vẫn ẩn.
2. **Tái sử dụng (Reusability)**  
   - Một API có thể được dùng bởi nhiều ứng dụng khác nhau.
3. **Độ mở (Extensibility)**  
   - Thêm tính năng mới mà không ảnh hưởng tới khách hàng hiện có.
4. **Tính bảo mật (Security)**  
   - Có thể giới hạn quyền truy cập, mã hóa dữ liệu.
5. **Tiết kiệm thời gian phát triển**  
   - Sử dụng những “đơn vị” đã sẵn có thay vì “tự làm từ đầu”.

---

## 4. Một ví dụ thực tế: API của Google Maps

- **Endpoint**: `https://maps.googleapis.com/maps/api/geocode/json`
- **Tham số**: `address=1600+Amphitheatre+Parkway,Mountain+View`
- **Phản hồi**: JSON chứa tọa độ GPS, địa chỉ chính xác.
- **Cách dùng**:  
  1. Gửi request từ ứng dụng của bạn.  
  2. Nhận dữ liệu JSON.  
  3. Hiển thị bản đồ hoặc tính toán tuyến đường.

---

## 5. Khi nào bạn nên dùng API?

- Khi bạn cần **giao tiếp** với dịch vụ bên ngoài (trạng thái, dữ liệu thị trường, thanh toán, v.v.).
- Khi xây dựng **đơn vị logic** riêng biệt trong một dự án lớn (microservices).
- Khi muốn **đóng gói** tính năng để lại cho người dùng khác sử dụng (SDK, API của phần mềm bạn phát triển).

---

## 6. Một vài lưu ý khi thiết kế API

| Lưu ý | Mô tả |
|-------|-------|
| **Đặt tên rõ ràng** | Endpoint, phương thức phải dễ hiểu. |
| **Sử dụng mã trạng thái HTTP** | 200 OK, 404 Not Found, 500 Internal Server Error. |
| **Chuyển đổi dữ liệu tiêu chuẩn** | JSON là chuẩn phổ biến, nhưng có thể dùng XML, Protobuf
[openai/gpt-oss-20b | stop=length | vào=78 ra=1000 | $0.000000 | 1.6s]

============================================================
B. Có system prompt
API giống như một bộ menu trong nhà hàng: bạn nói ra “món gì” và hệ thống sẽ trả về món đó cho bạn. Khi bạn muốn biết thời tiết, bạn chỉ gõ một câu lệnh nhỏ và máy tính sẽ trả về dự báo ngay lập tức.
[openai/gpt-oss-20b | stop=stop | vào=113 ra=338 | $0.000000 | 0.8s]

============================================================
C. Không có stop
1. Python  
2. Java  
3. C++  
4. JavaScript  
5. Ruby  
6. Go  
7. Rust  
8. Swift
[openai/gpt-oss-20b | stop=stop | vào=99 ra=189 | $0.000000 | 0.4s]

============================================================
C. stop=['4.']

[openai/gpt-oss-20b | stop=stop | vào=99 ra=168 | $0.000000 | 0.5s]

============================================================
D. max_tokens=30

[openai/gpt-oss-20b | stop=length | vào=82 ra=30 | $0.000000 | 0.3s]
(.venv) 


day 3
source .venv/Scripts/activate
python day3.py

## Ngày 3: Prompting cơ bản

**Task:** phân loại email vào billing / support / sales / spam. 10 mẫu, temperature=0.

### Dự đoán (viết trước khi chạy)
- Tốt nhất: ...
- Tệ nhất: ...

### Bảng so sánh
| Phiên bản | Kỹ thuật thêm vào | Đúng/10 | Token vào | Token ra |
|---|---|---|---|---|
| v1_toi_gian | không có | | | |
| v2_nhan_va_dinh_dang | nêu nhãn + chỉ trả nhãn | | | |
| v3_vai_tro_rang_buoc | vai trò + ràng buộc (system) | | | |
| v4_few_shot | + 4 ví dụ | | | |
| v5_dinh_nghia_va_uu_tien | + định nghĩa + quy tắc ưu tiên | | | |

### Mẫu hay bị sai
- ...

### Nhận xét
1. Kỹ thuật nào tăng điểm nhiều nhất? Cái giá về token là bao nhiêu?
2. Điểm thấp của v1 là do phân loại sai hay do định dạng khó đọc? (xem cột thô)
3. Dự đoán của tôi đúng/sai ở đâu?
4. Hạn chế của cách đo này (10 mẫu, chỉnh prompt trên chính tập đo).

$ python day3.py
Đang chạy v1_toi_gian ...
Đang chạy v2_nhan_va_dinh_dang ...
Đang chạy v3_vai_tro_rang_buoc ...
Đang chạy v4_few_shot ...
Đang chạy v5_dinh_nghia_va_uu_tien ...

======================================================================
Phiên bản                 Đúng/10   Token vào   Token ra  
v1_toi_gian               6/10      976         2355      
v2_nhan_va_dinh_dang      10/10     1242        819       
v3_vai_tro_rang_buoc      10/10     1432        724       
v4_few_shot               10/10     2422        611       
v5_dinh_nghia_va_uu_tien  10/10     3422        654       

Các mẫu sai:
[v1_toi_gian] đúng=billing | đoán=None | thô='**Loại email:** Yêu cầu hoàn tiền (đơn hàng bị trừ tiền hai lần).'
    Tôi bị trừ tiền hai lần cho đơn hàng #4521, xin hoàn lại giúp tôi.
[v1_toi_gian] đúng=support | đoán=None | thô='**Phân loại:**  \n- **Vấn đề đăng nhập:** Quên mật khẩu / không nhận được email khôi phục.'
    Tôi quên mật khẩu và email khôi phục không gửi về.
[v1_toi_gian] đúng=billing | đoán=None | thô='**Phân loại:** Yêu cầu hủy đăng ký (Subscription Cancellation)'
    Tôi muốn hủy gói đăng ký và không bị tính phí tháng sau.
[v1_toi_gian] đúng=sales | đoán=None | thô='**Phân loại email:**  \n- **Loại:** Yêu cầu nâng cấp gói (Pricing Inquiry / Upgrade Request)'
    App rất tốt, nhưng tôi bị giới hạn dung lượng nên muốn hỏi giá nâng cấp lên gói cao hơn.
(.venv) 

## Ngày 4: Hội thoại nhiều lượt

**Sản phẩm:** `chat_llm()` trong `llm.py`, `day4.py` (4 thí nghiệm), `chatbot.py` (CLI có lịch sử).

### Dự đoán (viết trước khi chạy)
- Thí nghiệm A, model sẽ trả lời: ...

### Kết quả
| Thí nghiệm | Kết quả |
|---|---|
| A. không gửi lịch sử | |
| B. có gửi lịch sử | |
| C. token vào qua 3 lượt | lượt 1: ... / lượt 2: ... / lượt 3: ... |
| D. lịch sử giả | |

### Bài học
1. Model không có trí nhớ; "nhớ" là do code gửi lại lịch sử.
2. Token vào tăng theo số lượt vì gửi lại toàn bộ lịch sử.
3. Nội dung trong messages là thứ model tin, kể cả khi là giả.
4. Khi lỗi hoặc đầu ra rỗng, phải giữ lịch sử nhất quán (bỏ lượt user vừa thêm).

### Câu hỏi còn mở
- Hội thoại 100 lượt thì chuyện gì xảy ra với token và giới hạn? (học ở ngày 13)