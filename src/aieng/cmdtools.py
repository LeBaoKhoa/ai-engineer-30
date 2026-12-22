import json
import os
import re
import signal
import subprocess
import sys
import tempfile
import time

from aieng.tools import ToolError

ALLOWED_COMMANDS = ("pytest", "git")
DEFAULT_TIMEOUT = 60
MAX_TIMEOUT = 120
MAX_OUTPUT_CHARS = 8000
MAX_ARGS = 20
MAX_ARG_LEN = 200

PYTEST_FLAGS = {"-q", "-v", "-x", "-s", "--tb=short", "--tb=line", "--tb=no"}
GIT_STATUS_FLAGS = {"--short", "-s", "--branch", "-b"}
GIT_DIFF_FLAGS = {"--stat", "--name-only", "--name-status", "--cached", "--staged"}

_KEYWORD_RE = re.compile(r"^[A-Za-z0-9_][A-Za-z0-9_.\-\[\]() ]{0,99}$")
_NODE_PART_RE = re.compile(r"^[A-Za-z0-9_.\-\[\]]+$")
_MAXFAIL_RE = re.compile(r"^--maxfail=\d{1,3}$")
_COUNT_RE = re.compile(
    r"(\d+) (passed|failed|skipped|errors?|xfailed|xpassed|warnings?|deselected)")
_COUNT_NAMES = {"errors": "error", "warnings": "warning"}
_STATUS = {0: "passed", 1: "failed", 2: "interrupted",
           3: "internal_error", 4: "usage_error", 5: "no_tests"}

# Chỉ những biến môi trường này được truyền cho tiến trình con
_ENV_KEEP = {"PATH", "SYSTEMROOT", "WINDIR", "TEMP", "TMP", "TMPDIR",
             "PATHEXT", "COMSPEC", "LANG", "LC_ALL"}

# pytest.ini riêng trong thư mục làm việc: pytest không tìm lên các thư mục cha
PYTEST_INI = "[pytest]\naddopts =\ntestpaths = .\n"


# ---------- kiểm tra tham số ----------
def _rel_path(ws, a):
    return ws.rel(ws.resolve(a))  # '.' nếu là thư mục gốc


def _pytest_target(ws, a):
    path, *nodes = a.split("::")
    rel = _rel_path(ws, path)
    for n in nodes:
        if not _NODE_PART_RE.match(n):
            raise ToolError("Tên test trong 'file::test' chỉ gồm chữ, số, _ . - [ ].")
    return "::".join([rel, *nodes])


def _pytest_argv(ws, args):
    flags, targets, i = [], [], 0
    while i < len(args):
        a = args[i]
        if a in PYTEST_FLAGS or _MAXFAIL_RE.match(a):
            flags.append(a)
        elif a == "-k":
            i += 1
            if i >= len(args) or not _KEYWORD_RE.match(args[i]):
                raise ToolError("-k cần một biểu thức ngắn gồm chữ, số, khoảng trắng và _ . - [ ] ( ).")
            flags += ["-k", args[i]]
        elif a.startswith("-"):
            raise ToolError(
                f"Tùy chọn '{a}' không được phép. Cho phép: "
                + ", ".join(sorted(PYTEST_FLAGS)) + ", --maxfail=N, -k 'biểu thức'.")
        else:
            targets.append(_pytest_target(ws, a))
        i += 1
    return [sys.executable, "-m", "pytest", "-p", "no:cacheprovider", "--color=no",
            "--no-header", "-rfE", *flags, *(targets or ["."])]


def _git_argv(ws, args):
    if not args:
        raise ToolError("git cần một lệnh con: status hoặc diff.")
    sub, rest = args[0], args[1:]
    if sub == "status":
        allowed, forced = GIT_STATUS_FLAGS, []
    elif sub == "diff":
        allowed, forced = GIT_DIFF_FLAGS, ["--no-ext-diff", "--no-textconv", "--no-color"]
    else:
        raise ToolError("Chỉ cho phép git status và git diff (chỉ đọc).")
    flags, paths, after_dd = [], [], False
    for a in rest:
        if after_dd:
            paths.append(_rel_path(ws, a))
        elif a == "--":
            after_dd = True
        elif a in allowed:
            flags.append(a)
        elif a.startswith("-"):
            raise ToolError(f"Tùy chọn '{a}' không được phép với git {sub}. "
                            "Cho phép: " + ", ".join(sorted(allowed)) + ".")
        else:
            raise ToolError("Đường dẫn phải đứng sau '--', ví dụ "
                            "[\"diff\", \"--stat\", \"--\", \"a.txt\"].")
    argv = ["git", "--no-pager", sub, *forced, *flags]
    if paths:
        argv += ["--", *paths]
    return argv


def build_argv(ws, command, args):
    if command not in ALLOWED_COMMANDS:
        raise ToolError("Chỉ được chạy: " + ", ".join(ALLOWED_COMMANDS) + ".")
    if args is None:
        args = []
    if not isinstance(args, list) or len(args) > MAX_ARGS:
        raise ToolError(f"args phải là danh sách tối đa {MAX_ARGS} chuỗi.")
    for a in args:
        if not isinstance(a, str) or len(a) > MAX_ARG_LEN or "\x00" in a:
            raise ToolError("Mỗi phần tử của args phải là chuỗi ngắn, không chứa ký tự lạ.")
    return _pytest_argv(ws, args) if command == "pytest" else _git_argv(ws, args)


def validate_timeout(t):
    if t is None:
        return float(DEFAULT_TIMEOUT)
    if isinstance(t, bool) or not isinstance(t, (int, float)):
        raise ToolError("timeout_seconds phải là một số.")
    if not 1 <= t <= MAX_TIMEOUT:
        raise ToolError(f"timeout_seconds phải trong khoảng 1 đến {MAX_TIMEOUT}.")
    return float(t)


# ---------- môi trường và tiến trình ----------
def clean_env(ws):
    env = {k: v for k, v in os.environ.items() if k.upper() in _ENV_KEEP}
    env.update({
        "PYTHONDONTWRITEBYTECODE": "1",
        "PYTHONUTF8": "1",
        "PYTHONIOENCODING": "utf-8",
        "NO_COLOR": "1",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_OPTIONAL_LOCKS": "0",
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_CONFIG_GLOBAL": os.devnull,
        # git không được đi lên thư mục cha để tìm repo (tránh thấy repo của dự án)
        "GIT_CEILING_DIRECTORIES": str(ws.root.parent),
    })
    return env


def _kill_tree(proc):
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)],
                           capture_output=True, timeout=10)
        else:
            os.killpg(proc.pid, signal.SIGKILL)
    except Exception:
        pass
    try:
        proc.kill()
    except Exception:
        pass


def _read_capped(f, limit=MAX_OUTPUT_CHARS):
    """Đọc đầu ra đã ghi; nếu quá dài giữ phần đầu và phần đuôi (tóm tắt pytest nằm ở đuôi)."""
    size = f.seek(0, os.SEEK_END)
    if size <= limit:
        f.seek(0)
        return f.read().decode("utf-8", errors="replace"), False
    half = limit // 2
    f.seek(0)
    head = f.read(half)
    f.seek(size - half)
    tail = f.read(half)
    text = (head.decode("utf-8", errors="replace")
            + f"\n[... đã cắt {size - limit} bytes ở giữa ...]\n"
            + tail.decode("utf-8", errors="replace"))
    return text, True


def _redact(text, ws):
    root = str(ws.root)
    for variant in {root, root.replace("\\", "/")}:
        text = text.replace(variant, "<workspace>")
    return text


def run_process(argv, cwd, env, timeout):
    extra = {}
    if os.name == "nt":
        extra["creationflags"] = subprocess.CREATE_NEW_PROCESS_GROUP
    else:
        extra["start_new_session"] = True
    with tempfile.TemporaryFile() as out:  # ghi vào file, không dùng pipe (tránh treo trên Windows)
        t0 = time.time()
        try:
            proc = subprocess.Popen(argv, cwd=str(cwd), env=env, stdin=subprocess.DEVNULL,
                                    stdout=out, stderr=subprocess.STDOUT, **extra)
        except FileNotFoundError:
            raise ToolError(f"Không tìm thấy chương trình '{argv[0]}' trên máy.")
        timed_out = False
        try:
            proc.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            _kill_tree(proc)
            try:
                proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                pass
        seconds = time.time() - t0
        text, truncated = _read_capped(out)
    return {"exit_code": None if timed_out else proc.returncode,
            "timed_out": timed_out, "seconds": round(seconds, 1),
            "output": text, "output_truncated": truncated}


# ---------- kết quả có cấu trúc ----------
def parse_pytest(text, exit_code, timed_out):
    status = "timeout" if timed_out else _STATUS.get(exit_code, f"exit_{exit_code}")
    counts = {}
    for line in reversed(text.splitlines()):
        if " in " in line:
            found = _COUNT_RE.findall(line)
            if found:
                for n, word in found:
                    counts[_COUNT_NAMES.get(word, word)] = int(n)
                break
    failures = [l.strip()[:200] for l in text.splitlines()
                if l.startswith(("FAILED ", "ERROR "))][:20]
    return {"status": status, "counts": counts, "failures": failures}


def run_command_impl(ws, command, args=None, timeout_seconds=None):
    timeout = validate_timeout(timeout_seconds)
    argv = build_argv(ws, command, args)
    if command == "pytest":
        ini = ws.root / "pytest.ini"
        if not ini.exists():
            ini.write_text(PYTEST_INI, encoding="utf-8")
    res = run_process(argv, ws.root, clean_env(ws), timeout)
    res["output"] = _redact(res["output"], ws)
    result = {"command": " ".join([command, *(args or [])]), **res}
    if command == "pytest":
        result["summary"] = parse_pytest(res["output"], res["exit_code"], res["timed_out"])
    return json.dumps(result, ensure_ascii=False)


CMD_TOOL_DEFS = [{"type": "function", "function": {
    "name": "run_command",
    "description": (
        "Chạy một lệnh trong danh sách cho phép, bên trong thư mục làm việc, có giới hạn thời gian. "
        "command chỉ là 'pytest' hoặc 'git'. "
        "pytest: args là danh sách chuỗi gồm đường dẫn test (ví dụ ['test_calc.py'] hoặc "
        "['test_calc.py::test_add']) và tùy chọn -v, -x, -s, -q, --tb=short, --tb=line, --tb=no, "
        "--maxfail=N, -k 'biểu thức'. Kết quả là JSON gồm exit_code, timed_out, output và "
        "summary (status, counts, failures). "
        "git: args[0] là 'status' hoặc 'diff' (chỉ đọc), kèm --short, --stat, --name-only... "
        "Không chạy được lệnh nào khác (ví dụ ls, python, rm). Để xem file hãy dùng list_dir và read_file."),
    "parameters": {"type": "object", "properties": {
        "command": {"type": "string", "enum": list(ALLOWED_COMMANDS)},
        "args": {"type": "array", "items": {"type": "string"},
                 "description": "Các tham số của lệnh, ví dụ ['test_calc.py', '-v']."},
        "timeout_seconds": {"type": "number",
                            "description": f"Giới hạn thời gian, 1 đến {MAX_TIMEOUT} giây (mặc định {DEFAULT_TIMEOUT})."}},
        "required": ["command"]}}}]


def make_command_tools(workspace):
    """Trả về (định nghĩa tool cho model, registry gắn với workspace)."""
    def run_command(command, args=None, timeout_seconds=None):
        return run_command_impl(workspace, command, args, timeout_seconds)
    return CMD_TOOL_DEFS, {"run_command": run_command}