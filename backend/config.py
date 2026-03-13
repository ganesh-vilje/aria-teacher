from pydantic_settings import BaseSettings
from typing import List

class Settings(BaseSettings):
    OPENAI_API_KEY: str = ""
    DEEPGRAM_API_KEY: str = ""
    SARVAM_API_KEY: str = ""  # for TTS (and STT when using Sarvam-only voice)
    USE_SARVAM_VOICE_ONLY: bool = False  # if True: STT+TTS both Sarvam (Indian + en); no Deepgram
    PINECONE_API_KEY: str = ""
    PINECONE_INDEX_NAME: str = "ai-teacher-knowledge"
    DATABASE_URL: str = "postgresql+asyncpg://postgres:password@localhost:5432/ai_teacher"
    APP_ENV: str = "development"
    CORS_ORIGINS: str = "http://localhost:3000"

    @property
    def cors_origins_list(self) -> List[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",")]

    class Config:
        env_file = ".env"
        extra = "ignore"

settings = Settings()
