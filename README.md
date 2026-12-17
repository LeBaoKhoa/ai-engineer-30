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
