import asyncio
import os
import json
import websockets
from dotenv import load_dotenv

async def test_deepgram():
    load_dotenv()
    key = os.getenv("DEEPGRAM_API_KEY")
    if not key:
        print("DEEPGRAM_API_KEY not found in .env")
        return

    print(f"Testing Deepgram with key: {key[:5]}...{key[-5:]}")
    
    url = "wss://api.deepgram.com/v1/listen?model=nova-2"
    headers = {"Authorization": f"Token {key}"}
    
    try:
        async with websockets.connect(url, extra_headers=headers) as ws:
            print("Successfully connected to Deepgram!")
            # Send a CloseStream message to finish cleanly
            await ws.send(json.dumps({"type": "CloseStream"}))
            print("Deepgram API Key is valid and working.")
    except Exception as e:
        print(f"Deepgram connection failed: {e}")

if __name__ == "__main__":
    asyncio.run(test_deepgram())
