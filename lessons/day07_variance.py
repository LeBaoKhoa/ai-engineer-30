import argparse
import collections
from pathlib import Path

from aieng.cli.analyze import analyze_text, read_text
from aieng.llm import LLMCallError
from aieng.structured import StructuredError

parser = argparse.ArgumentParser()
parser.add_argument("--runs", type=int, default=4)
parser.add_argument("--dir", default="data/samples")
args = parser.parse_args()

for path in sorted(Path(args.dir).glob("*.txt")):
    text, _, _ = read_text(path, 12000)
    print("=" * 60)
    print(path.name)
    for temp in (0.0, 1.0):
        imps, topic_sets, summaries, fails = [], [], [], 0
        for _ in range(args.runs):
            try:
                a, info = analyze_text(text, temperature=temp)
            except (StructuredError, LLMCallError) as e:
                fails += 1
                print("   lỗi:", str(e)[:150])
                continue
            imps.append(a.importance)
            topic_sets.append(tuple(sorted(t.lower() for t in a.topics)))
            summaries.append(a.summary)
        print(f"  temp={temp}: importance={dict(collections.Counter(imps))} | "
              f"{len(set(topic_sets))}/{len(topic_sets)} bộ chủ đề khác nhau | "
              f"{len(set(summaries))}/{len(summaries)} bản tóm tắt khác nhau | lỗi={fails}")
        for ts in sorted(set(topic_sets)):
            print("       chủ đề:", ", ".join(ts))