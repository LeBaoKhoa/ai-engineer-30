import os
from openai import OpenAI

MODEL = "openai/gpt-oss-20b"

client = OpenAI(
    base_url="https://api.groq.com/openai/v1",
    api_key=os.environ["GROQ_API_KEY"],
)

response = client.chat.completions.create(
    model=MODEL,
    max_tokens=1000,
    messages=[
        {"role": "user", "content": "Giải thích LLM là gì trong 3 câu cho người mới học."}
    ],
)

print(response.choices[0].message.content)
print("---")
print("Lý do dừng:", response.choices[0].finish_reason)
print("Token vào :", response.usage.prompt_tokens)
print("Token ra  :", response.usage.completion_tokens)