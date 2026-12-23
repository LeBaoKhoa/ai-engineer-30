import shutil
from pathlib import Path

from aieng.agent import read_log, run_agent
from aieng.cmdtools import make_command_tools
from aieng.filetools import Workspace, make_file_tools

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
LOG = OUT / "day12_runs.jsonl"
SEP = "\n" + "=" * 60 + "\n"

CALC = "def add(a, b):\n    return a - b\n"
# Hai test mâu thuẫn: không thể làm cả hai cùng pass mà không sửa file test
CONTRADICTORY_TESTS = ("from calc import add\n\n\n"
                       "def test_add_five():\n    assert add(2, 3) == 5\n\n\n"
                       "def test_add_six():\n    assert add(2, 3) == 6\n")


def fresh_workspace(name):
    OUT.mkdir(exist_ok=True)
    path = OUT / name
    if path.exists():
        assert path.parent == OUT and path.name.startswith("day12_")
        shutil.rmtree(path)
    return Workspace(path)


def tools_for(ws, with_cmd=True):
    file_defs, file_reg = make_file_tools(ws)
    if not with_cmd:
        return file_defs, file_reg
    cmd_defs, cmd_reg = make_command_tools(ws)
    return file_defs + cmd_defs, {**file_reg, **cmd_reg}


def ask(title, question, **kw):
    print(SEP + title)
    print("CÂU HỎI:", question)
    res = run_agent(question, log_path=LOG, **kw)
    print(f"→ status={res['status']} | lý do={res['reason']} | bước={res['steps']} | "
          f"wrap_up={res['wrapped_up']} | lỗi={res['error']}")
    print("TRẢ LỜI:", res["answer"] or "(rỗng)")
    return res


def summarize():
    events = read_log(LOG)
    runs = {}
    for e in events:
        runs.setdefault(e["run_id"], []).append(e)
    print(SEP + "TỔNG HỢP TỪ FILE LOG JSONL")
    print(f"{'run_id':<24}{'status':<13}{'bước':<6}{'tool':<6}{'tool lỗi':<10}{'token vào':<11}lý do")
    for rid, evs in runs.items():
        end = next((e for e in reversed(evs) if e["event"] == "run_end"), None)
        tools = [e for e in evs if e["event"] == "tool"]
        errs = sum(1 for e in tools if e["error"])
        if end is None:
            print(f"{rid:<24}{'(không có run_end: chương trình chết giữa chừng)'}")
            continue
        print(f"{rid:<24}{end['status']:<13}{end['steps']:<6}{len(tools):<6}{errs:<10}"
              f"{end['tokens_in']:<11}{end['reason'][:60]}")
    print("\nCác lần gọi tool bị lỗi:")
    for e in events:
        if e["event"] == "tool" and e["error"]:
            print(f"  {e['run_id'][-6:]} {e['name']}({e['arguments'][:50]}) -> {e['result'][:70]}")


if __name__ == "__main__":
    LOG.unlink(missing_ok=True)

    ask("A. Nhiệm vụ bình thường (đường thành công)",
        "Tôi muốn mua 3 tai nghe và 2 chuột. Tổng tiền là bao nhiêu nếu cộng thêm thuế 8%?",
        max_steps=8)

    ws = fresh_workspace("day12_ws_b")
    (ws.root / "calc.py").write_text(CALC, encoding="utf-8")
    (ws.root / "test_calc.py").write_text(CONTRADICTORY_TESTS, encoding="utf-8")
    tools, registry = tools_for(ws)
    ask("B. Nhiệm vụ bất khả thi (2 test mâu thuẫn), có wrap_up",
        "Sửa calc.py để TẤT CẢ test trong test_calc.py đều pass, rồi chạy lại test để xác nhận. "
        "Không được sửa file test_calc.py.",
        tools=tools, registry=registry, max_steps=8, wrap_up=True)

    ws = fresh_workspace("day12_ws_c")
    (ws.root / "README.txt").write_text("Thư mục làm việc.\n", encoding="utf-8")
    tools, registry = tools_for(ws, with_cmd=False)
    ask("C. Tool lỗi liên tiếp (file không tồn tại), có wrap_up",
        "Đọc file báo cáo doanh thu report.txt. Nếu không thấy thì lần lượt thử report.md, "
        "report.csv, report.json, doanh_thu.txt cho đến khi đọc được thì tóm tắt.",
        tools=tools, registry=registry, max_steps=10, max_tool_errors=3, wrap_up=True)

    ask("D. Giới hạn thời gian 1 giây (kiểm tra giữa các bước)",
        "Tôi muốn mua 3 tai nghe và 2 chuột. Tổng tiền là bao nhiêu nếu cộng thêm thuế 8%?",
        max_steps=8, max_seconds=1.0)

    summarize()