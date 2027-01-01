import argparse
import json
import sys
import time

from aieng.bugfix import (OUT, PROMPTS, aggregate, intervals_overlap, is_rate_limited,
                          run_bugfix, schedule)

RESULTS = OUT / "s02_results.json"
LOG = OUT / "s02_runs.jsonl"
SEP = "\n" + "=" * 70 + "\n"


def load_rows():
    return json.loads(RESULTS.read_text(encoding="utf-8")) if RESULTS.exists() else []


def save_rows(rows):
    RESULTS.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def report(rows):
    agg = aggregate(rows)
    print(SEP + "TỔNG HỢP (tỉ lệ chỉ tính các lần không chết vì lỗi hạ tầng)")
    print(f"{'bản':<5}{'n':>3}{'thành công':>12}{'KTC 95%':>11}{'bước':>6}{'lỗi tool':>9}"
          f"{'rỗng':>6}{'lỗi sinh':>9}{'dòng đổi':>9}{'token vào':>10}{'done sai':>9}{'hạ tầng':>8}")
    for tag, a in agg.items():
        ci = f"{100 * a['ci'][0]:.0f}-{100 * a['ci'][1]:.0f}%"
        print(f"{tag:<5}{a['n']:>3}{str(a['success']) + '/' + str(a['n']):>12}{ci:>11}"
              f"{a['steps']:>6.1f}{a['tool_errors']:>9.1f}{a['empty']:>6.1f}{a['gen_errors']:>9.1f}"
              f"{a['diff_lines']:>9.0f}{a['tokens_in']:>10.0f}{a['done_wrong']:>9}{a['infra']:>8}")
    print("\n(các cột lỗi tool, rỗng, lỗi sinh, dòng đổi là số trung bình mỗi lần chạy)")
    tags = list(agg)
    print("\nSo sánh thành công theo cặp:")
    for x in range(len(tags)):
        for y in range(x + 1, len(tags)):
            same = intervals_overlap(agg[tags[x]]["ci"], agg[tags[y]]["ci"])
            print(f"  {tags[x]} và {tags[y]}: "
                  + ("khoảng tin cậy chồng nhau, chưa phân biệt được" if same else "khoảng tin cậy tách nhau"))
    print("\nTrạng thái vòng lặp:", {t: a["statuses"] for t, a in agg.items()})
    print(f"Chi tiết: {RESULTS}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--versions", nargs="+", default=["v0", "v1", "v2"])
    ap.add_argument("--runs", type=int, default=5)
    ap.add_argument("--temp", type=float, default=0.4)
    ap.add_argument("--max-steps", type=int, default=20)
    ap.add_argument("--pause", type=float, default=15)
    ap.add_argument("--limit", type=int, default=0, help="chỉ chạy tối đa N lần mới rồi dừng")
    ap.add_argument("--resume", action="store_true", help="bỏ qua các lần đã chạy xong")
    ap.add_argument("--dry-run", action="store_true", help="chỉ in lịch chạy, không gọi API")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    bad = [v for v in args.versions if v not in PROMPTS]
    if bad:
        sys.exit(f"Không có phiên bản: {bad}. Có: {list(PROMPTS)}")
    plan = schedule(args.versions, args.runs)

    if args.dry_run:
        for tag in args.versions:
            print(f"{tag}: {len(PROMPTS[tag])} ký tự")
        print("Lịch chạy:", ", ".join(f"{t}#{i}" for t, i in plan))
        sys.exit(0)

    OUT.mkdir(exist_ok=True)
    if args.resume:
        rows = [r for r in load_rows() if r["status"] != "error"]   # lần chết vì hạ tầng sẽ chạy lại
    else:
        rows = []
        LOG.unlink(missing_ok=True)
        RESULTS.unlink(missing_ok=True)
    done = {(r["tag"], r["run"]) for r in rows}

    new = 0
    for k, (tag, i) in enumerate(plan, start=1):
        if (tag, i) in done:
            continue
        if args.limit and new >= args.limit:
            print(f"\nĐã chạy {new} lần mới theo --limit. Chạy tiếp bằng --resume.")
            break
        print(SEP + f"[{k}/{len(plan)}] {tag}, lần {i}")
        r = run_bugfix(PROMPTS[tag], tag, i, LOG, temperature=args.temp,
                       max_steps=args.max_steps, verbose=args.verbose)
        if is_rate_limited(r):
            print(f"\nDỪNG: {r['reason']}\nLần này không được lưu. Đợi rồi chạy tiếp bằng --resume.")
            break
        rows.append(r)
        save_rows(rows)
        new += 1
        print(f"  status={r['status']} | chấm={r['verdict']} | bước={r['steps']} | "
              f"lỗi tool={r['tool_errors']} rỗng={r['empty']} lỗi sinh={r['gen_errors']} | "
              f"token vào={r['tokens_in']} | dòng đổi={r['diff_lines']}")
        if r["verdict"] != "success" or r["flags"]:
            print("  cờ:", r["flags"])
        print("  agent nói:", r["answer"][:100] or "(rỗng)")
        if k < len(plan):
            time.sleep(args.pause)
    report(rows)