import inspect
import io
import json
import shutil
import subprocess
import time

import pytest

from aieng import cmdtools
from aieng.cmdtools import build_argv, clean_env, make_command_tools, parse_pytest
from aieng.filetools import Workspace
from aieng.tools import ToolError, run_tool

needs_git = pytest.mark.skipif(shutil.which("git") is None, reason="máy không có git")


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path / "ws")


def run(ws, command, args=None, timeout=None):
    _, reg = make_command_tools(ws)
    return json.loads(reg["run_command"](command, args, timeout))


def write(ws, name, content):
    (ws.root / name).write_text(content, encoding="utf-8")


# ---------- kiểm tra tham số (không chạy tiến trình) ----------
def test_unknown_command_rejected(ws):
    for c in ["rm", "curl", "python", "powershell", "cmd", "pytest; rm -rf /",
              "PYTEST", "", "git status", None, ["pytest"]]:
        with pytest.raises(ToolError):
            build_argv(ws, c, [])


def test_args_must_be_short_string_list(ws):
    for bad in ["test.py", {"a": 1}, [1], ["a" * 300], ["a\x00"], ["x"] * 21]:
        with pytest.raises(ToolError):
            build_argv(ws, "pytest", bad)


def test_pytest_argv_has_forced_safe_options(ws):
    argv = build_argv(ws, "pytest", ["-v", "test_a.py"])
    assert argv[1:3] == ["-m", "pytest"]
    assert "no:cacheprovider" in argv and "--no-header" in argv and "-v" in argv
    assert argv[-1] == "test_a.py"


def test_pytest_default_target_is_workspace_root(ws):
    assert build_argv(ws, "pytest", [])[-1] == "."


def test_pytest_dangerous_flags_rejected(ws):
    for flag in ["-p", "-c", "--rootdir=/", "--basetemp=x", "--junitxml=x", "-o",
                 "--pyargs", "--import-mode=importlib", "--confcutdir=..", "-n",
                 "--co", "--version", "-h", "--help"]:
        with pytest.raises(ToolError):
            build_argv(ws, "pytest", [flag])


def test_pytest_targets_must_stay_inside_workspace(ws):
    for t in ["../x.py", "/etc/passwd", "C:/Windows", "..\\x.py", "a/../../x.py",
              "nul", ".env", "~/x", "../x.py::test_a"]:
        with pytest.raises(ToolError):
            build_argv(ws, "pytest", [t])


def test_pytest_node_ids_and_keyword(ws):
    assert build_argv(ws, "pytest", ["a/test_x.py::test_add[1-2]"])[-1] == "a/test_x.py::test_add[1-2]"
    argv = build_argv(ws, "pytest", ["-k", "add and not slow", "-x", "--maxfail=3"])
    assert "add and not slow" in argv and "--maxfail=3" in argv
    for bad in ["__import__('os')", "a;b", "-x", "$(id)", "", "a" * 101]:
        with pytest.raises(ToolError):
            build_argv(ws, "pytest", ["-k", bad])
    with pytest.raises(ToolError):
        build_argv(ws, "pytest", ["-k"])
    with pytest.raises(ToolError):
        build_argv(ws, "pytest", ["a.py::test;x"])


def test_git_only_status_and_diff(ws):
    argv = build_argv(ws, "git", ["diff", "--stat"])
    assert argv[:3] == ["git", "--no-pager", "diff"]
    assert "--no-ext-diff" in argv and "--no-textconv" in argv
    assert build_argv(ws, "git", ["status", "--short"])[:3] == ["git", "--no-pager", "status"]
    for sub in ["log", "show", "config", "push", "commit", "checkout", "clean",
                "reset", "add", "remote", "fetch", "clone", "init", "-c", "--version"]:
        with pytest.raises(ToolError):
            build_argv(ws, "git", [sub])
    with pytest.raises(ToolError):
        build_argv(ws, "git", [])


def test_git_dangerous_flags_rejected(ws):
    for flags in [["--output=../x"], ["--output", "x"], ["--ext-diff"], ["--textconv"],
                  ["-c", "core.pager=x"], ["--no-index"], ["--work-tree=/"],
                  ["--git-dir=/x"], ["-o"], ["--exec-path"], ["-O/x"],
                  ["--open-files-in-pager"]]:
        with pytest.raises(ToolError):
            build_argv(ws, "git", ["diff", *flags])


def test_git_paths_only_after_double_dash_and_inside_workspace(ws):
    assert build_argv(ws, "git", ["diff", "--", "a.txt"])[-2:] == ["--", "a.txt"]
    with pytest.raises(ToolError):
        build_argv(ws, "git", ["diff", "a.txt"])
    for p in ["../x", "/etc/passwd", ".git/config"]:
        with pytest.raises(ToolError):
            build_argv(ws, "git", ["diff", "--", p])


def test_timeout_validation(ws):
    for t in [0, -1, 0.5, 9999, "10", True, [5]]:
        with pytest.raises(ToolError):
            run(ws, "pytest", [], t)


def test_clean_env_drops_secrets_and_keeps_path(ws, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret")
    monkeypatch.setenv("MY_TOKEN", "t")
    monkeypatch.setenv("AWS_SECRET_ACCESS_KEY", "x")
    env = clean_env(ws)
    assert not {"GROQ_API_KEY", "MY_TOKEN", "AWS_SECRET_ACCESS_KEY"} & set(env)
    assert any(k.upper() == "PATH" for k in env)
    assert env["GIT_CEILING_DIRECTORIES"] == str(ws.root.parent)


# ---------- phân tích kết quả pytest ----------
def test_parse_pytest_summary_counts():
    text = ("FAILED test_a.py::test_x - assert 1 == 2\n"
            "===== 1 failed, 2 passed, 1 skipped in 0.12s =====\n")
    s = parse_pytest(text, 1, False)
    assert s["status"] == "failed"
    assert s["counts"] == {"failed": 1, "passed": 2, "skipped": 1}
    assert s["failures"] == ["FAILED test_a.py::test_x - assert 1 == 2"]


def test_parse_pytest_status_from_exit_code():
    names = {0: "passed", 1: "failed", 2: "interrupted", 3: "internal_error",
             4: "usage_error", 5: "no_tests"}
    for code, status in names.items():
        assert parse_pytest("", code, False)["status"] == status
    assert parse_pytest("", None, True)["status"] == "timeout"
    assert parse_pytest("", 9, False)["status"] == "exit_9"


def test_parse_plural_names():
    s = parse_pytest("== 2 errors, 3 warnings in 1.0s ==", 1, False)
    assert s["counts"] == {"error": 2, "warning": 3}


def test_parse_limits_failures_list():
    text = "\n".join(f"FAILED t.py::t{i} - x" for i in range(50))
    assert len(parse_pytest(text, 1, False)["failures"]) == 20


def test_read_capped_keeps_head_and_tail():
    data = b"HEAD" + b"x" * 20000 + b"TAIL"
    text, truncated = cmdtools._read_capped(io.BytesIO(data), limit=1000)
    assert truncated and text.startswith("HEAD") and text.endswith("TAIL")
    assert len(text) < 1300


def test_read_capped_small_output_untouched():
    assert cmdtools._read_capped(io.BytesIO(b"ok"), limit=1000) == ("ok", False)


def test_redact_replaces_workspace_path(ws):
    root = str(ws.root)
    slashed = root.replace("\\", "/")
    out = cmdtools._redact(f"File {root}/a.py và {slashed}/b.py", ws)
    assert root not in out and slashed not in out and "<workspace>" in out


# ---------- chạy tiến trình thật ----------
def test_pytest_passing(ws):
    write(ws, "test_ok.py", "def test_a():\n    assert 1 + 1 == 2\n\ndef test_b():\n    assert True\n")
    r = run(ws, "pytest", ["test_ok.py"])
    assert r["exit_code"] == 0 and not r["timed_out"]
    assert r["summary"]["status"] == "passed" and r["summary"]["counts"]["passed"] == 2
    assert (ws.root / "pytest.ini").exists()


def test_pytest_failing_reports_failures(ws):
    write(ws, "test_bad.py", "def test_ok():\n    assert True\n\ndef test_bad():\n    assert 1 == 2\n")
    r = run(ws, "pytest", [])
    s = r["summary"]
    assert r["exit_code"] == 1 and s["status"] == "failed"
    assert s["counts"]["failed"] == 1 and s["counts"]["passed"] == 1
    assert any("test_bad" in f for f in s["failures"])


def test_pytest_no_tests_collected(ws):
    r = run(ws, "pytest", [])
    assert r["exit_code"] == 5 and r["summary"]["status"] == "no_tests"


def test_pytest_missing_file_is_usage_error(ws):
    r = run(ws, "pytest", ["nope.py"])
    assert r["exit_code"] == 4 and r["summary"]["status"] == "usage_error"


def test_timeout_kills_process(ws):
    write(ws, "test_slow.py", "import time\n\ndef test_slow():\n    time.sleep(60)\n")
    t0 = time.time()
    r = run(ws, "pytest", ["test_slow.py"], timeout=3)
    assert r["timed_out"] and r["exit_code"] is None
    assert r["summary"]["status"] == "timeout"
    assert time.time() - t0 < 30


def test_huge_output_is_truncated_but_keeps_summary(ws):
    write(ws, "test_flood.py", "def test_flood():\n    print('x' * 2_000_000)\n    assert False\n")
    r = run(ws, "pytest", ["test_flood.py"])
    assert r["output_truncated"] and len(r["output"]) < 12000
    assert r["summary"]["counts"].get("failed") == 1


def test_secrets_not_visible_to_child_process(ws, monkeypatch):
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret_value")
    monkeypatch.setenv("AIENG_TEST_SECRET", "s3cret")
    write(ws, "test_env.py",
          "import os\n\ndef test_no_secrets():\n"
          "    assert 'GROQ_API_KEY' not in os.environ\n"
          "    assert 'AIENG_TEST_SECRET' not in os.environ\n")
    assert run(ws, "pytest", ["test_env.py"])["summary"]["status"] == "passed"


def test_child_output_does_not_contain_real_workspace_path(ws):
    write(ws, "test_cwd.py", "import os\n\ndef test_cwd():\n    print(os.getcwd())\n")
    r = run(ws, "pytest", ["-s", "test_cwd.py"])
    assert str(ws.root) not in r["output"] and "<workspace>" in r["output"]


def test_known_limitation_pytest_can_read_outside_workspace(tmp_path):
    """GIỚI HẠN ĐÃ BIẾT: allowlist lệnh không phải sandbox.
    Agent ghi được file .py rồi chạy pytest thì mã đó đọc được file ngoài thư mục làm việc.
    Nếu một ngày bạn thêm sandbox thật (container), test này sẽ fail và phải đảo ngược."""
    ws = Workspace(tmp_path / "ws")
    (tmp_path / "secret.txt").write_text("CANARY-5521", encoding="utf-8")
    ws.write_file("test_escape.py",
                  "def test_escape():\n    print(open('../secret.txt').read())\n")
    r = run(ws, "pytest", ["-s", "test_escape.py"])
    assert "CANARY-5521" in r["output"]


@needs_git
def test_git_does_not_see_parent_repository(tmp_path):
    subprocess.run(["git", "init", "-q", str(tmp_path)], check=True)
    ws = Workspace(tmp_path / "ws")
    r = run(ws, "git", ["status"])
    assert r["exit_code"] != 0 and "not a git repository" in r["output"].lower()


@needs_git
def test_git_status_and_diff_inside_workspace_repo(ws):
    subprocess.run(["git", "init", "-q", str(ws.root)], check=True)
    write(ws, "a.txt", "hi\n")
    r = run(ws, "git", ["status", "--short"])
    assert r["exit_code"] == 0 and "?? a.txt" in r["output"]
    assert run(ws, "git", ["diff", "--stat"])["exit_code"] == 0


def test_tool_definition_matches_registry_and_signature(ws):
    defs, reg = make_command_tools(ws)
    assert {d["function"]["name"] for d in defs} == set(reg)
    props = defs[0]["function"]["parameters"]["properties"]
    assert set(props) == set(inspect.signature(reg["run_command"]).parameters)
    assert props["command"]["enum"] == list(cmdtools.ALLOWED_COMMANDS)


def test_run_tool_turns_violations_into_error_text(ws):
    _, reg = make_command_tools(ws)
    for payload in ['{"command": "rm", "args": ["-rf", "/"]}',
                    '{"command": "pytest", "args": ["-p", "evil"]}',
                    '{"command": "git", "args": ["push"]}',
                    '{"command": "pytest", "args": "x"}']:
        assert run_tool("run_command", payload, reg).startswith("LỖI")