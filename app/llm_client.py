import os
from openai import AsyncOpenAI

async def analyze_diff(filename: str, patch: str) -> list[str]:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        print("OPENAI_API_KEY not set, skipping LLM analysis.")
        return []
    client = AsyncOpenAI(api_key=api_key)
    prompt = f"Analyze diff for `{filename}`. Diff:\n{patch}"
    try:
        response = await client.chat.completions.create(
            model="gpt-4o",
            messages=[{"role": "user", "content": prompt}],
            temperature=0.2, max_tokens=500
        )
        content = response.choices[0].message.content.strip()
        if content:
            return [content]
    except Exception as e:
        print(f"LLM Error: {e}")
    return []
