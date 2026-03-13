import asyncio
import os
import sys
from dotenv import load_dotenv

# Add parent dir to path
sys.path.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.config import settings
from backend.voice.stt import DeepgramSTT

async def test_deepgram():
    print(f"Testing Deepgram with API Key: {settings.DEEPGRAM_API_KEY[:5]}...")
    
    def on_transcript(text, is_final):
        status = "[FINAL]" if is_final else "[PARTIAL]"
        print(f"{status} {text}")

    stt = DeepgramSTT(on_transcript=on_transcript)
    try:
        await stt.start()
        print("Connected! Send some dummy audio data...")
        
        # Send 1 second of silence (linear16, 16kHz)
        silence = b'\x00\x00' * 16000 
        await stt.send_audio(silence)
        
        await asyncio.sleep(2)
        await stt.stop()
        print("Test complete. If you saw no errors, Deepgram is working.")
    except Exception as e:
        print(f"Deepgram Test Failed: {e}")

if __name__ == "__main__":
    load_dotenv(dotenv_path="backend/.env")
    asyncio.run(test_deepgram())
