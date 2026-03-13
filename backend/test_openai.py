import asyncio
import os
from openai import AsyncOpenAI
from dotenv import load_dotenv

async def test():
    load_dotenv()
    key = os.getenv("OPENAI_API_KEY")
    print(f"Key starts with: {key[:10]}...")
    client = AsyncOpenAI(api_key=key)
    try:
        resp = await client.models.list()
        print("Successfully connected to OpenAI")
    except Exception as e:
        print(f"OpenAI connection failed: {e}")

if __name__ == "__main__":
    asyncio.run(test())
