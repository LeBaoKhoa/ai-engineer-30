import argparse
import json
import time

from aieng.extract import extract, ExtractionError

# (email, category đúng, order_id đúng hoặc None, amount_vnd đúng hoặc None)
SAMPLES = [
    ("Đơn hàng #4521 bị trừ tiền hai lần, mỗi lần 350.000đ, hoàn lại giúp mình.", "billing", "4521", 350000),
    ("App báo lỗi 500 khi đăng nhập, mình cần gấp vì đang họp với khách.", "support", None, None),
    ("Cho mình báo giá gói 50 user, ngân sách khoảng 20 triệu mỗi năm.", "sales", None, 20000000),
    ("Chúc mừng bạn trúng iPhone! Bấm link để nhận thưởng ngay!!!", "spam", None, None),
    ("Hóa đơn HD-2093 tháng này là 1.200.000đ, cao hơn tháng trước, kiểm tra giúp.", "billing", "HD-2093", 1200000),
    ("Mình quên mật khẩu, email khôi phục không gửi về.", "support", None, None),
    ("Công ty mình muốn xem demo sản phẩm vào tuần sau, ai liên hệ được ạ?", "sales", None, None),
    ("Việc nhẹ lương cao tại nhà, không cần vốn, nhắn Zalo ngay.", "spam", None, None),
    ("Hủy gói đăng ký giúp mình, đơn #7788, đừng tính phí tháng sau.", "billing", "7788", None),
    ("Gói Free hết dung lượng, nâng lên gói Pro giá bao nhiêu?", "sales", None, None),
    ("Đơn #1002 chưa giao dù đã quá hẹn 5 ngày.", "support", "1002", None),
    ("Mình cần hoàn 2.500.000đ cho đơn ORD-556 vì hàng lỗi, rất bức xúc, sẽ khiếu nại nếu không giải quyết hôm nay.", "billing", "ORD-556", 2500000),
    ("Xuất file báo cáo ra Excel bằng cách nào ạ?", "support", None, None),
    ("Có chiết khấu khi mua số lượng lớn không?", "sales", None, None),
    ("Thẻ của mình bị từ chối khi thanh toán 890.000đ, mã đơn #3310.", "billing", "3310", 890000),
    ("Vay nhanh lãi 0%, duyệt trong 5 phút, bấm vào đây.", "spam", None, None),
    ("Tài khoản bị khóa sau khi đổi mật khẩu, mình không làm việc được.", "support", None, None),
    ("Cần xuất hóa đơn VAT cho đơn #9021 trị giá 4.800.000đ.", "billing", "9021", 4800000),
    ("Mình muốn mua thêm 10 license, gửi báo giá giúp.", "sales", None, None),
    ("Ứng dụng chạy chậm vài hôm nay, không gấp đâu.", "support", None, None),
]


def norm_ids(xs):
    """Chuẩn hóa danh sách mã đơn để so sánh: bỏ '#', viết hoa, sắp xếp."""
    return sorted(x.strip().lstrip("#").upper() for x in xs)


parser = argparse.ArgumentParser()
parser.add_argument("--temp", type=float, default=0)
parser.add_argument("--no-json-mode", action="store_true")
args = parser.parse_args()

print(f"Cấu hình: temperature={args.temp}, json_mode={not args.no_json_mode}")

stats = {"first_try": 0, "retried": 0, "failed": 0,
         "cat": 0, "oid": 0, "amt": 0, "tok_in": 0, "tok_out": 0}
rows = []

for text, cat, oid, amt in SAMPLES:
    expected_ids = [] if oid is None else [oid]
    try:
        ticket, info = extract(text, temperature=args.temp,
                               json_mode=not args.no_json_mode)
    except ExtractionError as e:
        stats["failed"] += 1
        rows.append({"text": text, "error": str(e)})
        print(f"[LỖI] {text[:50]}... -> {str(e)[:150]}")
        time.sleep(2.2)
        continue

    stats["first_try" if info["attempts"] == 1 else "retried"] += 1
    stats["tok_in"] += info["tokens_in"]
    stats["tok_out"] += info["tokens_out"]
    stats["cat"] += ticket.category == cat
    stats["oid"] += norm_ids(ticket.order_ids) == norm_ids(expected_ids)
    stats["amt"] += ticket.amount_vnd == amt

    flags = []
    if ticket.category != cat:
        flags.append(f"category: đúng={cat} đoán={ticket.category}")
    if norm_ids(ticket.order_ids) != norm_ids(expected_ids):
        flags.append(f"order_ids: đúng={expected_ids} đoán={ticket.order_ids}")
    if ticket.amount_vnd != amt:
        flags.append(f"amount: đúng={amt} đoán={ticket.amount_vnd}")
    if info["attempts"] > 1:
        flags.append(f"cần {info['attempts']} lần thử; lỗi đầu: {info['errors'][0][:120]}")
    if flags:
        print(f"[CHÚ Ý] {text[:50]}...")
        for f in flags:
            print("    -", f)

    rows.append({"text": text, "ticket": ticket.model_dump(), "attempts": info["attempts"]})
    time.sleep(2.2)  # tránh giới hạn request/phút của gói miễn phí

n = len(SAMPLES)
print("\n" + "=" * 60)
print(f"Hợp lệ ngay lần đầu : {stats['first_try']}/{n}")
print(f"Hợp lệ sau retry    : {stats['retried']}/{n}")
print(f"Thất bại            : {stats['failed']}/{n}")
print(f"Đúng category       : {stats['cat']}/{n}")
print(f"Đúng order_ids      : {stats['oid']}/{n}")
print(f"Đúng amount_vnd     : {stats['amt']}/{n}")
print(f"Token (các mẫu thành công): vào={stats['tok_in']} ra={stats['tok_out']}")

with open("outputs/results_day5.json", "w", encoding="utf-8") as f:
    json.dump(rows, f, ensure_ascii=False, indent=2)