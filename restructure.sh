#!/usr/bin/env bash
set -euo pipefail

# 0. Thư mục mới
mkdir -p src/aieng/cli tests lessons scripts data docs outputs

# 1. Package dùng chung
git mv llm.py structured.py extract.py tools.py agent.py src/aieng/
git mv analyze.py src/aieng/cli/analyze.py
touch src/aieng/__init__.py src/aieng/cli/__init__.py

# 2. Test
git mv test_agent.py test_extract.py test_llm.py test_structured.py test_tools.py tests/

# 3. Bài học theo ngày
git mv hello_llm.py      lessons/day01_hello_llm.py
git mv day2.py           lessons/day02_params_cost.py
git mv day3.py           lessons/day03_prompting.py
git mv day4.py           lessons/day04_multi_turn.py
git mv chatbot.py        lessons/day04_chatbot.py
git mv day5.py           lessons/day05_extract_eval.py
git mv day5_hard.py      lessons/day05_extract_hard.py
git mv day6.py           lessons/day06_reliability.py
git mv day7_variance.py  lessons/day07_variance.py
git mv day8.py           lessons/day08_tool_use.py
git mv day9.py           lessons/day09_agent_loop.py
git mv day9_extra.py     lessons/day09_extra.py

# 4. Tiện ích, dữ liệu, tài liệu
git mv list_models.py make_samples.py scripts/
git mv samples data/samples
git mv NOTES.md docs/NOTES.md
git mv README.md docs/analyze.md

# 5. Dọn file sinh ra và file rác
for f in results_day3.json results_day5.json; do
  git rm -q -f --cached "$f" 2>/dev/null || true
  if [ -f "$f" ]; then mv "$f" outputs/; fi
done
if [ -d traces ]; then mv traces outputs/traces; fi
rm -f rong.txt structure.txt
touch outputs/.gitkeep

# 6. Sửa import: tên module cũ thành aieng.<tên>
FILES=$(find src tests lessons scripts -name '*.py')
sed -i -E \
  -e 's/^from (llm|tools|agent|extract|structured) import/from aieng.\1 import/' \
  -e 's/^from analyze import/from aieng.cli.analyze import/' \
  -e 's/^import (llm|agent)[[:space:]]*$/from aieng import \1/' \
  -e 's/^import analyze[[:space:]]*$/from aieng.cli import analyze/' \
  $FILES

# Chuỗi đích của unittest.mock.patch trong test cũng phải đổi theo
sed -i -E 's/"(llm|extract|structured|agent)\./"aieng.\1./g' tests/*.py

# 7. Sửa đường dẫn dữ liệu và kết quả
sed -i 's|open("results_day3.json"|open("outputs/results_day3.json"|' lessons/day03_prompting.py
sed -i 's|open("results_day5.json"|open("outputs/results_day5.json"|' lessons/day05_extract_eval.py
sed -i -e 's|Path("traces").mkdir(exist_ok=True)|Path("outputs/traces").mkdir(parents=True, exist_ok=True)|' \
       -e 's|Path("traces", save_as)|Path("outputs/traces", save_as)|' \
       -e 's|traces/{save_as}|outputs/traces/{save_as}|' lessons/day09_agent_loop.py
sed -i -e 's|Path("samples")|Path("data/samples")|' \
       -e 's|Path("samples", name)|Path("data/samples", name)|' \
       -e 's|"samples/" + name|"data/samples/" + name|' scripts/make_samples.py
sed -i 's|default="samples"|default="data/samples"|' lessons/day07_variance.py
sed -i -e 's|python analyze.py samples/|aieng-analyze data/samples/|g' \
       -e 's|python analyze.py|aieng-analyze|g' \
       -e 's|python test_structured.py|pytest tests/test_structured.py|g' docs/analyze.md

# 8. File cấu hình
cat > pyproject.toml <<'EOF'
[build-system]
requires = ["setuptools>=68"]
build-backend = "setuptools.build_meta"

[project]
name = "aieng"
version = "0.1.0"
description = "Học AI engineering: LLM wrapper, structured output, tool use, agent loop"
requires-python = ">=3.11"
dependencies = ["openai", "python-dotenv", "pydantic"]

[project.optional-dependencies]
dev = ["pytest"]

[project.scripts]
aieng-analyze = "aieng.cli.analyze:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
EOF

cat > .gitignore <<'EOF'
.venv/
.env
__pycache__/
*.pyc
*.egg-info/
.pytest_cache/
outputs/*
!outputs/.gitkeep
EOF

cat > .env.example <<'EOF'
GROQ_API_KEY=
EOF

cat > README.md <<'EOF'
# ai-engineer-30

Lộ trình học AI engineering: gọi LLM, structured output, tool use, agent loop.

## Cấu trúc
    src/aieng/        thư viện dùng chung (llm, structured, extract, tools, agent, cli)
    tests/            test, không gọi API thật
    lessons/          script bài học theo ngày
    scripts/          tiện ích (list_models, make_samples)
    data/samples/     dữ liệu mẫu
    docs/             nhật ký học (NOTES.md) và tài liệu công cụ analyze
    outputs/          kết quả chạy, không commit

## Cài đặt
    python -m venv .venv
    source .venv/Scripts/activate      # Git Bash/MSYS2; cmd: .venv\Scripts\activate
    pip install -e ".[dev]"
    cp .env.example .env               # rồi điền GROQ_API_KEY

## Dùng (chạy từ thư mục gốc)
    aieng-analyze data/samples/urgent.txt
    python lessons/day09_agent_loop.py

## Kiểm thử
    pytest -q
EOF

# 9. Kiểm tra: hai lệnh dưới phải KHÔNG in ra dòng nào
echo "--- import cũ còn sót (phải trống) ---"
grep -rnE '^(from|import) (llm|tools|agent|extract|structured|analyze)\b' src tests lessons scripts || true
echo "--- chuỗi patch cũ còn sót (phải trống) ---"
grep -rnE '"(llm|extract|structured|agent)\.' tests || true
echo "Xong. Tiếp theo: pip install -e \".[dev]\" rồi pytest -q"