from pathlib import Path

from aieng.tools import ToolError

# src/aieng/filetools.py -> parents[2] là thư mục gốc dự án
DEFAULT_WORKSPACE = Path(__file__).resolve().parents[2] / "workspace"

MAX_READ_CHARS = 20_000
MAX_WRITE_BYTES = 100_000
MAX_LIST_ENTRIES = 200
WRITABLE_SUFFIXES = {".txt", ".md", ".json", ".csv", ".py", ".log"}
_RESERVED = {"con", "prn", "aux", "nul",
             *(f"com{i}" for i in range(1, 10)),
             *(f"lpt{i}" for i in range(1, 10))}


class Workspace:
    """Thư mục làm việc: mọi thao tác file đều bị giam trong self.root."""

    def __init__(self, root=DEFAULT_WORKSPACE):
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def rel(self, p):
        return p.relative_to(self.root).as_posix()

    def resolve(self, path):
        """Đổi đường dẫn tương đối của model thành đường dẫn thật, bảo đảm nằm trong root."""
        if not isinstance(path, str):
            raise ToolError("path phải là chuỗi.")
        raw = path.strip()
        if "\x00" in raw:
            raise ToolError("path chứa ký tự không hợp lệ.")
        if raw.startswith(("/", "\\", "~")) or ":" in raw:
            raise ToolError(
                "Chỉ dùng đường dẫn tương đối trong thư mục làm việc "
                "(không bắt đầu bằng '/', '\\' hay '~', không có ổ đĩa hay dấu ':')."
            )
        clean = []
        for part in raw.replace("\\", "/").split("/"):
            if part in ("", "."):
                continue
            if part == "..":
                raise ToolError("Không được dùng '..' trong đường dẫn.")
            if part != part.rstrip(" ."):
                raise ToolError("Tên file hoặc thư mục không được kết thúc bằng dấu chấm hay dấu cách.")
            low = part.lower()
            if low.split(".")[0] in _RESERVED:
                raise ToolError(f"Tên '{part}' là tên đặc biệt của Windows, không dùng được.")
            if low.startswith(".env") or low == ".git":
                raise ToolError(f"Không được truy cập '{part}'.")
            clean.append(part)

        candidate = self.root.joinpath(*clean).resolve()  # đi qua symlink và '..'
        if not candidate.is_relative_to(self.root):
            raise ToolError("Đường dẫn nằm ngoài thư mục làm việc.")
        return candidate

    def list_dir(self, path="."):
        p = self.resolve(path)
        if not p.exists():
            raise ToolError(f"Không tìm thấy: {path}")
        if not p.is_dir():
            raise ToolError(f"{path} không phải thư mục.")
        entries = sorted(p.iterdir(), key=lambda e: (not e.is_dir(), e.name.lower()))
        lines = []
        for e in entries[:MAX_LIST_ENTRIES]:
            if e.is_symlink():
                lines.append(f"[link]  {e.name} (liên kết, bị chặn)")
            elif e.is_dir():
                lines.append(f"[dir]  {e.name}/")
            else:
                try:
                    size = e.stat().st_size
                except OSError:
                    size = "?"
                lines.append(f"[file] {e.name} ({size} bytes)")
        if len(entries) > MAX_LIST_ENTRIES:
            lines.append(f"... còn {len(entries) - MAX_LIST_ENTRIES} mục nữa")
        return "\n".join(lines) or "(thư mục trống)"

    def read_file(self, path):
        p = self.resolve(path)
        if not p.exists():
            raise ToolError(f"Không tìm thấy file: {path}")
        if p.is_dir():
            raise ToolError(f"{path} là thư mục, hãy dùng list_dir.")
        size = p.stat().st_size
        try:
            with open(p, "r", encoding="utf-8") as f:
                text = f.read(MAX_READ_CHARS + 1)
        except UnicodeDecodeError:
            raise ToolError("File không phải văn bản UTF-8, không đọc được.")
        except OSError as e:
            raise ToolError(f"Không đọc được file ({type(e).__name__}).")
        if not text:
            return "(file rỗng)"
        if len(text) > MAX_READ_CHARS:
            return (text[:MAX_READ_CHARS]
                    + f"\n[... đã cắt: chỉ hiển thị {MAX_READ_CHARS} ký tự đầu, "
                      f"file dài {size} bytes]")
        return text

    def write_file(self, path, content, overwrite=False):
        if not isinstance(content, str):
            raise ToolError("content phải là chuỗi.")
        if not isinstance(overwrite, bool):
            raise ToolError("overwrite phải là true hoặc false.")
        size = len(content.encode("utf-8"))
        if size > MAX_WRITE_BYTES:
            raise ToolError(f"Nội dung quá lớn ({size} bytes, tối đa {MAX_WRITE_BYTES}).")

        p = self.resolve(path)
        if p == self.root:
            raise ToolError("path phải là tên file.")
        if p.suffix.lower() not in WRITABLE_SUFFIXES:
            raise ToolError("Chỉ được ghi các loại file: "
                            + ", ".join(sorted(WRITABLE_SUFFIXES)) + ".")
        if p.is_dir():
            raise ToolError(f"{path} là thư mục.")
        existed = p.exists()
        if existed and not overwrite:
            raise ToolError(f"File '{path}' đã tồn tại. "
                            "Nếu thực sự muốn ghi đè, gọi lại với overwrite=true.")

        try:
            p.parent.mkdir(parents=True, exist_ok=True)
        except OSError as e:
            raise ToolError(f"Không tạo được thư mục ({type(e).__name__}).")
        try:
            # mode "x" tạo mới nguyên tử: lỗi nếu file đã xuất hiện giữa lúc kiểm tra và lúc ghi
            with open(p, "w" if overwrite else "x", encoding="utf-8", newline="\n") as f:
                f.write(content)
        except FileExistsError:
            raise ToolError("File vừa được tạo ở nơi khác; gọi lại với overwrite=true nếu muốn ghi đè.")
        except OSError as e:
            raise ToolError(f"Không ghi được file ({type(e).__name__}).")
        return f"Đã {'ghi đè' if existed else 'tạo'} {self.rel(p)} ({size} bytes)."


FILE_TOOL_DEFS = [
    {"type": "function", "function": {
        "name": "list_dir",
        "description": ("Liệt kê file và thư mục trong thư mục làm việc. path là đường dẫn "
                        "tương đối (mặc định '.' là thư mục gốc). Chỉ truy cập được bên trong "
                        "thư mục làm việc."),
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string",
                     "description": "Đường dẫn tương đối, ví dụ 'notes' hoặc '.'."}},
            "required": []}}},
    {"type": "function", "function": {
        "name": "read_file",
        "description": (f"Đọc nội dung một file văn bản UTF-8 trong thư mục làm việc. "
                        f"Nội dung dài hơn {MAX_READ_CHARS} ký tự sẽ bị cắt."),
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string",
                     "description": "Đường dẫn tương đối, ví dụ 'notes/todo.md'."}},
            "required": ["path"]}}},
    {"type": "function", "function": {
        "name": "write_file",
        "description": ("Tạo file văn bản trong thư mục làm việc (tự tạo thư mục cha). "
                        "Không ghi đè file đã tồn tại trừ khi overwrite=true. "
                        "Chỉ ghi được: " + ", ".join(sorted(WRITABLE_SUFFIXES))
                        + f". Tối đa {MAX_WRITE_BYTES} bytes."),
        "parameters": {"type": "object", "properties": {
            "path": {"type": "string", "description": "Đường dẫn tương đối của file."},
            "content": {"type": "string", "description": "Nội dung văn bản cần ghi."},
            "overwrite": {"type": "boolean",
                          "description": "true nếu muốn ghi đè file đã tồn tại."}},
            "required": ["path", "content"]}}},
]


def make_file_tools(workspace=None):
    """Trả về (định nghĩa tool cho model, registry gắn với workspace)."""
    ws = workspace or Workspace()
    registry = {"list_dir": ws.list_dir, "read_file": ws.read_file,
                "write_file": ws.write_file}
    return FILE_TOOL_DEFS, registry