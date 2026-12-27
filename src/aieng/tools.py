import ast
import inspect
import json
import operator
from datetime import datetime, timedelta, timezone


class ToolError(Exception):
    """Lỗi do tham số không hợp lệ; thông báo sẽ được gửi lại cho model đọc."""


# ---------- Tool 1: giờ hiện tại ----------
def get_current_time(utc_offset_hours=7.0):
    if not isinstance(utc_offset_hours, (int, float)) or isinstance(utc_offset_hours, bool):
        raise ToolError("utc_offset_hours phải là một số.")
    if not -12 <= utc_offset_hours <= 14:
        raise ToolError("utc_offset_hours phải nằm trong khoảng -12 đến 14.")
    tz = timezone(timedelta(hours=utc_offset_hours))
    now = datetime.now(tz)
    return now.strftime("%Y-%m-%d %H:%M:%S") + f" (UTC{utc_offset_hours:+g})"


# ---------- Tool 2: máy tính an toàn ----------
# Không dùng eval(): biểu thức do model sinh ra là dữ liệu chưa tin cậy.
_BIN = {
    ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
    ast.Div: operator.truediv, ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod, ast.Pow: operator.pow,
}
_UN = {ast.UAdd: operator.pos, ast.USub: operator.neg}


def _eval(node):
    if isinstance(node, ast.Expression):
        return _eval(node.body)
    if (isinstance(node, ast.Constant) and isinstance(node.value, (int, float))
            and not isinstance(node.value, bool)):
        return node.value
    if isinstance(node, ast.UnaryOp) and type(node.op) in _UN:
        return _UN[type(node.op)](_eval(node.operand))
    if isinstance(node, ast.BinOp) and type(node.op) in _BIN:
        left, right = _eval(node.left), _eval(node.right)
        if isinstance(node.op, ast.Pow) and (abs(right) > 100 or abs(left) > 1e9):
            raise ToolError("Phép lũy thừa quá lớn.")
        return _BIN[type(node.op)](left, right)
    raise ToolError("Chỉ hỗ trợ số và các phép + - * / // % ** cùng dấu ngoặc.")


def calculate(expression):
    if not isinstance(expression, str):
        raise ToolError("expression phải là chuỗi.")
    if len(expression) > 200:
        raise ToolError("Biểu thức quá dài (tối đa 200 ký tự).")
    try:
        tree = ast.parse(expression.strip(), mode="eval")
    except SyntaxError:
        raise ToolError("Biểu thức không hợp lệ.")
    return _eval(tree)


# ---------- Tool 3: tra giá (dữ liệu giả để học) ----------
PRICE_LIST = {"tai nghe": 450000, "chuột": 250000, "bàn phím": 900000}


def lookup_price(product):
    if not isinstance(product, str):
        raise ToolError("product phải là chuỗi.")
    key = product.strip().lower()
    if key not in PRICE_LIST:
        raise ToolError(
            f"Không có sản phẩm '{product}'. Sản phẩm hiện có: "
            + ", ".join(PRICE_LIST) + "."
        )
    return PRICE_LIST[key]


# ---------- Khai báo tool cho model ----------
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "get_current_time",
            "description": ("Lấy ngày giờ hiện tại theo múi giờ chỉ định. "
                            "Dùng khi người dùng hỏi bây giờ là mấy giờ hoặc hôm nay là ngày nào. "
                            "Nếu không nêu múi giờ thì dùng giờ Việt Nam (UTC+7)."),
            "parameters": {
                "type": "object",
                "properties": {
                    "utc_offset_hours": {
                        "type": "number",
                        "description": "Độ lệch so với UTC theo giờ, ví dụ 7 cho Việt Nam, 9 cho Nhật Bản, 0 cho London mùa đông.",
                    }
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "calculate",
            "description": ("Tính một biểu thức số học chính xác. Dùng cho mọi phép tính cần độ chính xác, "
                            "đặc biệt với số lớn. Hỗ trợ + - * / // % ** và dấu ngoặc. "
                            "Không hỗ trợ hàm hay biến."),
            "parameters": {
                "type": "object",
                "properties": {
                    "expression": {
                        "type": "string",
                        "description": "Biểu thức cần tính, ví dụ '(12 + 8) * 3.5'.",
                    }
                },
                "required": ["expression"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "lookup_price",
            "description": ("Tra đơn giá (đồng Việt Nam) của một sản phẩm theo tên. "
                            "Chỉ có dữ liệu cho: tai nghe, chuột, bàn phím. "
                            "Dùng khi cần giá để tính tổng tiền."),
            "parameters": {
                "type": "object",
                "properties": {
                    "product": {"type": "string",
                                "description": "Tên sản phẩm, ví dụ 'tai nghe'."}
                },
                "required": ["product"],
            },
        },
    },
]

REGISTRY = {"get_current_time": get_current_time, "calculate": calculate,
            "lookup_price": lookup_price}


def _signature_of(fn):
    try:
        return inspect.signature(fn)
    except (TypeError, ValueError):
        return None


def run_tool(name, arguments_json, registry=None):
    """Chạy tool theo yêu cầu của model. Luôn trả về chuỗi; lỗi trả về dạng 'LỖI: ...'."""
    fn = (registry if registry is not None else REGISTRY).get(name)
    if fn is None:
        return f"LỖI: không có tool tên '{name}'."
    try:
        args = json.loads(arguments_json or "{}")
    except json.JSONDecodeError as e:
        return f"LỖI: tham số không phải JSON hợp lệ ({e})."
    if not isinstance(args, dict):
        return "LỖI: tham số phải là một đối tượng JSON."

    sig = _signature_of(fn)
    if sig is not None:
        try:
            sig.bind(**args)
        except TypeError:
            names = ", ".join(sig.parameters) or "(không có tham số)"
            return f"LỖI: tham số sai tên hoặc thiếu. Tool '{name}' nhận: {names}."

    try:
        return str(fn(**args))
    except ToolError as e:
        return f"LỖI: {e}"
    except Exception as e:  # ví dụ chia cho 0, hoặc lỗi bên trong tool
        return f"LỖI: {type(e).__name__}: {e}"


def assistant_message(result):
    """Dựng message 'assistant' có tool_calls từ kết quả của chat_llm, để gửi lại lượt sau."""
    msg = result["message"]
    out = {"role": "assistant", "content": msg.content or ""}
    if result["tool_calls"]:
        out["tool_calls"] = [
            {
                "id": tc.id,
                "type": "function",
                "function": {"name": tc.function.name,
                             "arguments": tc.function.arguments},
            }
            for tc in result["tool_calls"]
        ]
    return out