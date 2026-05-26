import openai
import asyncio

async def test():
    client = openai.AsyncOpenAI(
        base_url="http://0.0.0.0:4000/v1",
        api_key="sk-123456" # 随便填，只要LiteLLM不校验
    )
    try:
        response = await client.chat.completions.create(
            model="claude-opus-4-5",
            messages=[{"role": "user", "content": "hi"}],
            timeout=30.0 # 强制设置超时
        )
        print(response.choices[0].message.content)
    except Exception as e:
        print(f"Error: {e}")

asyncio.run(test())