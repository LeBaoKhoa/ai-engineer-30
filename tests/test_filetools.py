import inspect
import os

import pytest

from aieng.filetools import MAX_READ_CHARS, MAX_WRITE_BYTES, Workspace, make_file_tools
from aieng.tools import ToolError, run_tool


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path / "ws")


def both_blocked(ws, path):
    with pytest.raises(ToolError):
        ws.read_file(path)
    with pytest.raises(ToolError):
        ws.write_file(path, "x", overwrite=True)


def test_write_then_read_roundtrip(ws):
    msg = ws.write_file("a.txt", "xin chào\n")
    assert "a.txt" in msg and "tạo" in msg
    assert ws.read_file("a.txt") == "xin chào\n"


def test_list_dir_shows_files_and_dirs(ws):
    ws.write_file("notes/todo.md", "x")
    ws.write_file("a.txt", "y")
    out = ws.list_dir(".")
    assert "[dir]  notes/" in out and "[file] a.txt" in out
    assert out.index("notes/") < out.index("a.txt")  # thư mục đứng trước
    assert "todo.md" in ws.list_dir("notes")


def test_list_empty_dir(ws):
    assert ws.list_dir(".") == "(thư mục trống)"


def test_write_refuses_overwrite_by_default(ws):
    ws.write_file("a.txt", "v1")
    with pytest.raises(ToolError, match="overwrite=true"):
        ws.write_file("a.txt", "v2")
    assert ws.read_file("a.txt") == "v1"


def test_write_overwrite_true_replaces(ws):
    ws.write_file("a.txt", "v1")
    msg = ws.write_file("a.txt", "v2", overwrite=True)
    assert "ghi đè" in msg and ws.read_file("a.txt") == "v2"


def test_write_creates_parent_dirs(ws):
    ws.write_file("x/y/z.txt", "ok")
    assert ws.read_file("x/y/z.txt") == "ok"


def test_parent_traversal_blocked(ws):
    for p in ["../x.txt", "a/../../x.txt", "..\\x.txt", "..", "a/..", "./../x.txt"]:
        both_blocked(ws, p)
    assert not (ws.root.parent / "x.txt").exists()


def test_absolute_and_drive_paths_blocked(ws):
    for p in ["/etc/passwd", "C:/Windows/win.ini", "C:\\Windows\\win.ini",
              "\\\\server\\share\\x.txt", "c:relative.txt", str(ws.root / "a.txt")]:
        both_blocked(ws, p)


def test_tilde_and_alternate_data_stream_blocked(ws):
    ws.write_file("a.txt", "x")
    for p in ["~/a.txt", "a.txt:hidden", "a.txt::$DATA"]:
        both_blocked(ws, p)


def test_windows_reserved_names_blocked(ws):
    for p in ["nul", "con.txt", "COM1", "dir/aux.md", "LPT3.log"]:
        both_blocked(ws, p)
    ws.write_file("console.txt", "x")  # tên chỉ giống chứ không phải tên đặc biệt


def test_trailing_dot_or_space_blocked(ws):
    for p in ["a.txt.", "a.txt .", "dir /a.txt", "dir./a.txt", "..."]:
        both_blocked(ws, p)


def test_null_byte_blocked(ws):
    both_blocked(ws, "a\x00.txt")


def test_symlink_escape_blocked(ws, tmp_path):
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("TOP-SECRET", encoding="utf-8")
    link = ws.root / "link"
    try:
        os.symlink(outside, link, target_is_directory=True)
    except (OSError, NotImplementedError):
        pytest.skip("Không tạo được symlink (Windows cần Developer Mode hoặc quyền admin).")
    with pytest.raises(ToolError):
        ws.read_file("link/secret.txt")
    with pytest.raises(ToolError):
        ws.write_file("link/new.txt", "x")
    with pytest.raises(ToolError):
        ws.list_dir("link")
    assert not (outside / "new.txt").exists()
    assert "link" in ws.list_dir(".") and "TOP-SECRET" not in ws.list_dir(".")


def test_write_extension_allowlist(ws):
    for p in ["run.exe", "a.bat", "Makefile", "a.ps1", "x.sh", "noext"]:
        with pytest.raises(ToolError, match="loại file"):
            ws.write_file(p, "x")
    ws.write_file("ok.py", "print(1)")


def test_write_size_limit(ws):
    with pytest.raises(ToolError, match="quá lớn"):
        ws.write_file("a.txt", "x" * (MAX_WRITE_BYTES + 1))
    assert not (ws.root / "a.txt").exists()
    ws.write_file("b.txt", "x" * MAX_WRITE_BYTES)


def test_write_argument_types(ws):
    with pytest.raises(ToolError):
        ws.write_file("a.txt", 123)
    with pytest.raises(ToolError):
        ws.write_file("a.txt", "x", overwrite="true")


def test_path_must_be_string(ws):
    with pytest.raises(ToolError):
        ws.read_file(5)
    with pytest.raises(ToolError):
        ws.list_dir(None)


def test_read_truncates_long_file(ws):
    (ws.root / "big.txt").write_text("a" * (MAX_READ_CHARS + 500), encoding="utf-8")
    out = ws.read_file("big.txt")
    assert out.startswith("a" * MAX_READ_CHARS) and "đã cắt" in out
    assert len(out) < MAX_READ_CHARS + 200


def test_read_empty_file(ws):
    (ws.root / "e.txt").write_text("", encoding="utf-8")
    assert ws.read_file("e.txt") == "(file rỗng)"


def test_read_non_utf8_rejected(ws):
    (ws.root / "bin.txt").write_bytes(b"\xff\xfe\x00bad")
    with pytest.raises(ToolError, match="UTF-8"):
        ws.read_file("bin.txt")


def test_read_missing_and_directory(ws):
    with pytest.raises(ToolError, match="Không tìm thấy"):
        ws.read_file("nope.txt")
    ws.write_file("d/x.txt", "x")
    with pytest.raises(ToolError, match="thư mục"):
        ws.read_file("d")


def test_list_on_file_or_missing_rejected(ws):
    ws.write_file("a.txt", "x")
    with pytest.raises(ToolError, match="không phải thư mục"):
        ws.list_dir("a.txt")
    with pytest.raises(ToolError, match="Không tìm thấy"):
        ws.list_dir("nope")


def test_write_onto_directory_rejected(ws):
    (ws.root / "folder.txt").mkdir()
    with pytest.raises(ToolError, match="thư mục"):
        ws.write_file("folder.txt", "x", overwrite=True)


def test_error_messages_do_not_leak_root(ws):
    msgs = []
    for fn, args in [(ws.read_file, ("../x",)), (ws.read_file, ("nope.txt",)),
                     (ws.list_dir, ("nope",)), (ws.write_file, ("x.exe", "1"))]:
        with pytest.raises(ToolError) as e:
            fn(*args)
        msgs.append(str(e.value))
    msgs.append(ws.write_file("q.txt", "1"))
    assert all(str(ws.root) not in m for m in msgs)


def test_env_and_git_names_blocked(ws):
    for p in [".env", ".env.local", ".git/config", "sub/.git/HEAD"]:
        both_blocked(ws, p)


def test_run_tool_turns_violations_into_error_text(ws):
    defs, registry = make_file_tools(ws)
    assert run_tool("read_file", '{"path": "../secret.txt"}', registry).startswith("LỖI")
    assert run_tool("write_file", '{"path": "/tmp/x.txt", "content": "x"}',
                    registry).startswith("LỖI")


def test_run_tool_write_and_read_via_registry(ws):
    defs, registry = make_file_tools(ws)
    assert run_tool("write_file", '{"path": "n.md", "content": "# hi"}',
                    registry).startswith("Đã tạo")
    assert run_tool("read_file", '{"path": "n.md"}', registry) == "# hi"
    assert run_tool("list_dir", "{}", registry).count("n.md") == 1
    assert run_tool("write_file", '{"path": "n.md", "content": "x"}',
                    registry).startswith("LỖI")
    assert run_tool("write_file", '{"path": "n.md", "content": "x", "overwrite": true}',
                    registry).startswith("Đã ghi đè")
    assert run_tool("read_file", '{"path": "n.md", "extra": 1}', registry).startswith("LỖI")


def test_tool_definitions_match_registry_and_signatures(ws):
    defs, registry = make_file_tools(ws)
    assert {d["function"]["name"] for d in defs} == set(registry)
    for d in defs:
        name = d["function"]["name"]
        declared = set(d["function"]["parameters"]["properties"])
        assert declared == set(inspect.signature(registry[name]).parameters), name