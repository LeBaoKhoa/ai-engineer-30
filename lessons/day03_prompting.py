import json
import time
from aieng.llm import call_llm

LABELS = ["billing", "support", "sales", "spam"]

# (email, nhãn đúng). 10 mẫu, trong đó mẫu 9 và 10 cố ý khó.
SAMPLES = [
    ("Tôi bị trừ tiền hai lần cho đơn hàng #4521, xin hoàn lại giúp tôi.", "billing"),
    ("App cứ báo lỗi 500 mỗi khi tôi bấm Đăng nhập, đã cài lại nhưng không được.", "support"),
    ("Bên bạn có gói doanh nghiệp cho 50 người dùng không? Cho mình xin báo giá.", "sales"),
    ("CHÚC MỪNG! Bạn đã trúng iPhone 15. Bấm vào link để nhận thưởng ngay!!!", "spam"),
    ("Hóa đơn tháng này của tôi cao bất thường, nhờ kiểm tra lại chi tiết giúp.", "billing"),
    ("Tôi quên mật khẩu và email khôi phục không gửi về.", "support"),
    ("Công ty tôi muốn xem demo sản phẩm vào tuần sau, ai liên hệ được ạ?", "sales"),
    ("Kiếm 20 triệu mỗi tháng tại nhà, không cần vốn, liên hệ Zalo ngay.", "spam"),
    ("Tôi muốn hủy gói đăng ký và không bị tính phí tháng sau.", "billing"),
    ("App rất tốt, nhưng tôi bị giới hạn dung lượng nên muốn hỏi giá nâng cấp lên gói cao hơn.", "sales"),
]

# Ví dụ few-shot: KHÔNG được trùng với 10 mẫu ở trên.
FEW_SHOT = """Ví dụ:

Email: Mình chưa nhận được hóa đơn VAT cho tháng trước.
Nhãn: billing

Email: Trang web load rất chậm và không tải được file.
Nhãn: support

Email: Cho mình hỏi chính sách chiết khấu khi mua số lượng lớn.
Nhãn: sales

Email: Vay tiền nhanh lãi suất 0%, duyệt trong 5 phút, bấm vào đây.
Nhãn: spam"""

BASE_SYSTEM = (
    "Bạn là trợ lý phân loại email chăm sóc khách hàng của một công ty phần mềm. "
    "Bạn luôn trả lời bằng đúng một từ thuộc: billing, support, sales, spam. "
    "Không giải thích, không thêm ký tự nào khác."
)

DEFINITIONS = """
Định nghĩa nhãn:
- billing: thanh toán, hóa đơn, hoàn tiền, phí, đăng ký hoặc hủy gói.
- support: lỗi kỹ thuật, đăng nhập, tài khoản, cách sử dụng.
- sales: hỏi giá, báo giá, demo, mua hàng, nâng cấp gói.
- spam: quảng cáo không mong muốn, lừa đảo, trúng thưởng.

Nếu email có nhiều ý, chọn nhãn theo việc người gửi muốn công ty làm nhất."""

PROMPTS = {
    "v1_toi_gian": {
        "system": None,
        "user": "Phân loại email sau:\n\n{email}",
    },
    "v2_nhan_va_dinh_dang": {
        "system": None,
        "user": (
            "Phân loại email sau vào đúng một nhãn trong: billing, support, sales, spam.\n"
            "Chỉ trả về nhãn, không giải thích.\n\nEmail: {email}"
        ),
    },
    "v3_vai_tro_rang_buoc": {
        "system": BASE_SYSTEM,
        "user": "Email: {email}",
    },
    "v4_few_shot": {
        "system": BASE_SYSTEM + "\n\n" + FEW_SHOT,
        "user": "Email: {email}\nNhãn:",
    },
    "v5_dinh_nghia_va_uu_tien": {
        "system": BASE_SYSTEM + "\n" + DEFINITIONS + "\n\n" + FEW_SHOT,
        "user": "Email: {email}\nNhãn:",
    },
}


def parse_label(text):
    """Trả về nhãn nếu đầu ra chứa đúng một nhãn hợp lệ, ngược lại None."""
    t = text.lower()
    found = [label for label in LABELS if label in t]
    return found[0] if len(found) == 1 else None


def run_prompt(name, cfg):
    correct, tokens_in, tokens_out, details = 0, 0, 0, []
    for email, truth in SAMPLES:
        try:
            r = call_llm(
                user=cfg["user"].format(email=email),
                system=cfg["system"],
                temperature=0,
                max_tokens=1000,
                verbose=False,
            )
            raw, pred = r["text"].strip(), parse_label(r["text"])
            tokens_in += r["tokens_in"]
            tokens_out += r["tokens_out"]
        except Exception as e:
            raw, pred = f"LOI: {e}", None
        ok = pred == truth
        correct += ok
        details.append({"email": email, "truth": truth, "pred": pred,
                        "raw": raw[:120], "ok": ok})
        time.sleep(2.2)  # tránh vượt giới hạn request/phút của gói miễn phí
    return {"name": name, "correct": correct, "tokens_in": tokens_in,
            "tokens_out": tokens_out, "details": details}


results = []
for name, cfg in PROMPTS.items():
    print(f"Đang chạy {name} ...")
    results.append(run_prompt(name, cfg))

print("\n" + "=" * 70)
print(f"{'Phiên bản':<26}{'Đúng/10':<10}{'Token vào':<12}{'Token ra':<10}")
for r in results:
    print(f"{r['name']:<26}{str(r['correct']) + '/10':<10}"
          f"{r['tokens_in']:<12}{r['tokens_out']:<10}")

print("\nCác mẫu sai:")
for r in results:
    for d in r["details"]:
        if not d["ok"]:
            print(f"[{r['name']}] đúng={d['truth']} | đoán={d['pred']} | "
                  f"thô={d['raw']!r}\n    {d['email']}")

with open("outputs/results_day3.json", "w", encoding="utf-8") as f:
    json.dump(results, f, ensure_ascii=False, indent=2)