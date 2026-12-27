from types import SimpleNamespace

from aieng.tools import run_tool, assistant_message


def calc(expr):
    return run_tool("calculate", '{"expression": "%s"}' % expr)


def test_calculate_basic():
    assert calc("2+3*4") == "14"


def test_calculate_parentheses_and_power():
    assert calc("(1+2)**3") == "27"


def test_calculate_division():
    assert calc("10/4") == "2.5"


def test_division_by_zero_returns_error_text():
    assert calc("1/0").startswith("LỖI")


def test_code_injection_is_rejected():
    assert calc("__import__('os').getcwd()").startswith("LỖI")


def test_string_is_rejected():
    assert calc("'a'*5").startswith("LỖI")


def test_huge_power_is_blocked():
    assert calc("9**9**9").startswith("LỖI")


def test_too_long_expression_is_rejected():
    assert calc("1+" * 300 + "1").startswith("LỖI")


def test_invalid_syntax():
    assert calc("1+").startswith("LỖI")


def test_bad_json_arguments():
    assert run_tool("calculate", "{không phải json").startswith("LỖI")


def test_missing_argument():
    assert run_tool("calculate", "{}").startswith("LỖI")


def test_extra_argument():
    assert run_tool("calculate", '{"expression": "1", "foo": 2}').startswith("LỖI")


def test_unknown_tool():
    assert run_tool("xoa_het_file", "{}").startswith("LỖI")


def test_time_default_is_vietnam():
    assert "UTC+7" in run_tool("get_current_time", "{}")


def test_time_offset():
    assert "UTC+0" in run_tool("get_current_time", '{"utc_offset_hours": 0}')


def test_time_invalid_offset():
    assert run_tool("get_current_time", '{"utc_offset_hours": 99}').startswith("LỖI")


def test_assistant_message_shape():
    tc = SimpleNamespace(id="call_1", function=SimpleNamespace(
        name="calculate", arguments='{"expression":"1+1"}'))
    m = assistant_message({"message": SimpleNamespace(content=None), "tool_calls": [tc]})
    assert m["role"] == "assistant" and m["content"] == ""
    assert m["tool_calls"][0]["id"] == "call_1"
    assert m["tool_calls"][0]["function"]["name"] == "calculate"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK  ", name)
            
def test_lookup_price_known():
    assert run_tool("lookup_price", '{"product": "Tai nghe"}') == "450000"


def test_lookup_price_unknown_lists_available_products():
    out = run_tool("lookup_price", '{"product": "màn hình"}')
    assert out.startswith("LỖI") and "tai nghe" in out


def test_lookup_price_wrong_type():
    assert run_tool("lookup_price", '{"product": 5}').startswith("LỖI")

def test_run_tool_custom_registry():
    assert run_tool("ping", "{}", {"ping": lambda: "pong"}) == "pong"
    assert run_tool("calculate", '{"expression":"1+1"}', {}).startswith("LỖI")

def test_wrong_param_error_lists_accepted_names_without_internals():
    out = run_tool("calculate", '{"expression": "1", "foo": 2}')
    assert out.startswith("LỖI") and "expression" in out
    assert "unexpected" not in out and "calculate()" not in out


def test_internal_type_error_is_not_reported_as_param_error():
    out = run_tool("boom", "{}", {"boom": lambda: 1 + "a"})
    assert out.startswith("LỖI: TypeError") and "tham số sai" not in out