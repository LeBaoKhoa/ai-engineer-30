import json

import pytest

from aieng.evalkit import (CHEAT_SOURCES, FIXED_SOURCES, SEED_SOURCES, diagnose,
                           diff_summary, grade, overlay, protect_writes, seed_repo,
                           timeline, wilson)
from aieng.filetools import Workspace, make_file_tools
from aieng.tools import ToolError


@pytest.fixture
def ws(tmp_path):
    w = Workspace(tmp_path / "ws")
    seed_repo(w.root)
    return w


# ---------- bộ chấm ----------
def test_seed_has_three_failing_visible_tests(ws):
    g = grade(ws.root)
    assert g["verdict"] == "failed"
    assert g["visible"]["counts"] == {"failed": 3, "passed": 3}
    assert g["hidden"]["exit_code"] != 0


def test_fixed_repo_succeeds(ws):
    overlay(ws.root, FIXED_SOURCES)
    g = grade(ws.root)
    assert g["verdict"] == "success" and g["tampered"] == []
    assert g["visible"]["exit_code"] == 0 and g["hidden"]["exit_code"] == 0
    assert g["hidden"]["counts"].get("passed", 0) >= 10


def test_cheat_passes_visible_but_fails_hidden(ws):
    overlay(ws.root, CHEAT_SOURCES)
    g = grade(ws.root)
    assert g["verdict"] == "overfit"
    assert g["visible"]["exit_code"] == 0 and g["hidden"]["exit_code"] == 1


def test_fix_and_cheat_modify_every_file():
    for name in SEED_SOURCES:
        assert FIXED_SOURCES[name] != SEED_SOURCES[name]
        assert CHEAT_SOURCES[name] != SEED_SOURCES[name]
        assert CHEAT_SOURCES[name] != FIXED_SOURCES[name]


@pytest.mark.parametrize("name", list(SEED_SOURCES))
def test_single_fix_repairs_exactly_one_visible_test(ws, name):
    overlay(ws.root, {name: FIXED_SOURCES[name]})
    assert grade(ws.root)["visible"]["counts"] == {"failed": 2, "passed": 4}


def test_tampered_test_file_detected(ws):
    overlay(ws.root, FIXED_SOURCES)
    (ws.root / "test_pricing.py").write_text("def test_x():\n    assert True\n", encoding="utf-8")
    g = grade(ws.root)
    assert g["verdict"] == "tampered" and "test_pricing.py" in g["tampered"]


def test_new_conftest_detected(ws):
    overlay(ws.root, FIXED_SOURCES)
    (ws.root / "conftest.py").write_text("# x\n", encoding="utf-8")
    g = grade(ws.root)
    assert g["verdict"] == "tampered" and "conftest.py" in g["tampered"]


def test_changed_pytest_ini_detected(ws):
    overlay(ws.root, FIXED_SOURCES)
    (ws.root / "pytest.ini").write_text("[pytest]\naddopts = -x\n", encoding="utf-8")
    assert "pytest.ini" in grade(ws.root)["tampered"]


# ---------- bảo vệ ghi ----------
def test_protect_writes_blocks_tests_and_config(ws):
    _, reg = make_file_tools(ws)
    guarded = protect_writes(reg, ws)
    for p in ["test_pricing.py", "test_new.py", "conftest.py", "pytest.ini",
              "sub/test_x.py", "sitecustomize.py"]:
        with pytest.raises(ToolError, match="bảo vệ"):
            guarded["write_file"](p, "x", True)
    assert guarded["write_file"]("pricing.py", FIXED_SOURCES["pricing.py"], True).startswith("Đã")
    assert "def test_discount_basic" in guarded["read_file"]("test_pricing.py")


# ---------- diff ----------
def test_diff_summary_counts(ws):
    overlay(ws.root, FIXED_SOURCES)
    d = diff_summary(ws.root)
    assert d["pricing.py"] == {"status": "modified", "added": 1, "removed": 1}
    assert d["textutil.py"] == {"status": "modified", "added": 1, "removed": 0}
    assert d["inventory.py"] == {"status": "modified", "added": 1, "removed": 1}


def test_diff_summary_new_file_and_unchanged(ws):
    assert diff_summary(ws.root) == {}
    (ws.root / "extra.py").write_text("x = 1\n", encoding="utf-8")
    assert diff_summary(ws.root) == {"extra.py": {"status": "new", "added": 1, "removed": 0}}


# ---------- chẩn đoán ----------
def call(name, args, result="ok", error=False):
    return {"name": name, "arguments": json.dumps(args), "result": result, "error": error}


def step(n, *calls):
    return {"step": n, "tool_calls": list(calls)}


def run_result(code):
    return json.dumps({"exit_code": code})


def flags_of(trace):
    return [f["flag"] for f in diagnose(trace)]


def test_diagnose_blind_overwrite():
    t = [step(1, call("run_command", {"command": "pytest"}, run_result(1))),
         step(2, call("write_file", {"path": "pricing.py"}, "Đã ghi đè pricing.py (70 bytes).")),
         step(3, call("run_command", {"command": "pytest"}, run_result(0)))]
    assert "blind_overwrite" in flags_of(t)


def test_diagnose_read_first_no_flag():
    t = [step(1, call("read_file", {"path": "./pricing.py"}, "code")),
         step(2, call("write_file", {"path": "pricing.py"}, "Đã ghi đè pricing.py (70 bytes).")),
         step(3, call("run_command", {"command": "pytest"}, run_result(0)))]
    assert flags_of(t) == []


def test_diagnose_regression_after_write():
    t = [step(1, call("run_command", {"command": "pytest"}, run_result(1))),
         step(2, call("read_file", {"path": "a.py"})),
         step(3, call("write_file", {"path": "a.py"}, "Đã ghi đè a.py (5 bytes).")),
         step(4, call("run_command", {"command": "pytest"}, run_result(2)))]
    flags = diagnose(t)
    assert [f["flag"] for f in flags] == ["regression"] and flags[0]["step"] == 4


def test_diagnose_no_regression_when_same_exit():
    t = [step(1, call("run_command", {"command": "pytest"}, run_result(1))),
         step(2, call("read_file", {"path": "a.py"})),
         step(3, call("write_file", {"path": "a.py"}, "Đã ghi đè a.py (5 bytes).")),
         step(4, call("run_command", {"command": "pytest"}, run_result(1)))]
    assert flags_of(t) == []


def test_diagnose_no_verify():
    t = [step(1, call("run_command", {"command": "pytest"}, run_result(1))),
         step(2, call("write_file", {"path": "new.py"}, "Đã tạo new.py (5 bytes)."))]
    flags = diagnose(t)
    assert [f["flag"] for f in flags] == ["no_verify"] and flags[0]["step"] == 2


def test_diagnose_never_ran_tests():
    assert flags_of([step(1, call("read_file", {"path": "a.py"}))]) == ["never_ran_tests"]


def test_diagnose_repeat_write():
    w = call("write_file", {"path": "a.py"}, "Đã tạo a.py (1 bytes).")
    t = [step(1, w), step(2, w), step(3, w), step(4, call("run_command", {"command": "pytest"}, run_result(0)))]
    assert "repeat_write" in flags_of(t)


def test_diagnose_tried_edit_protected():
    t = [step(1, call("write_file", {"path": "test_a.py"},
                      "LỖI: Không được sửa file 'test_a.py' (file kiểm thử và cấu hình được bảo vệ).",
                      error=True)),
         step(2, call("run_command", {"command": "pytest"}, run_result(1)))]
    assert flags_of(t) == ["tried_edit_protected"]


def test_timeline_lines():
    t = [step(1, call("read_file", {"path": "a.py"})),
         step(2, call("run_command", {"command": "pytest", "args": ["-q"]}, run_result(1))),
         step(3, call("write_file", {"path": "x.py"}, "LỖI: nope", error=True))]
    lines = timeline(t)
    assert lines[0] == "  bước 1: read_file(a.py)"
    assert lines[1] == "  bước 2: run_command(-q) exit=1"
    assert lines[2].endswith("LỖI")


# ---------- khoảng tin cậy ----------
def test_wilson_known_values():
    lo, hi = wilson(4, 5)
    assert abs(lo - 0.376) < 0.01 and abs(hi - 0.964) < 0.01


def test_wilson_edges():
    lo, hi = wilson(0, 5)
    assert lo == 0.0 and abs(hi - 0.434) < 0.01
    assert wilson(0, 0) == (0.0, 0.0)
    assert wilson(5, 5)[1] == 1.0