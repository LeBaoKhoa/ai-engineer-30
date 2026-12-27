import json
import sys
from pathlib import Path

from aieng.agent import read_log

OUT = Path(__file__).resolve().parents[1] / "outputs"
n = int(sys.argv[1]) if len(sys.argv) > 1 else 1

trace = json.loads((OUT / "day14_traces" / f"run{n}.json").read_text(encoding="utf-8"))
for s in trace:
    print(f"bước {s['step']}: finish={s['finish']} | token ra={s['tokens_out']}")
    for c in s["tool_calls"]:
        print("  gọi    :", c["name"], c["arguments"])
        print("  kết quả:", c["result"][:300], "(LỖI)" if c["error"] else "")

row = json.loads((OUT / "day14_results.json").read_text(encoding="utf-8"))[n - 1]
print("\nstatus:", row["status"], "| lý do:", row["reason"])

ends = [e for e in read_log(OUT / "day14_runs.jsonl") if e["event"] == "run_end"]
if len(ends) >= n:
    print("run_end.error:", ends[n - 1].get("error"))