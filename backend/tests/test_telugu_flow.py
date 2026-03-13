"""Test Telugu language detection and TTS routing."""
import asyncio
import re

import pytest

# Telugu script range
def has_telugu_script(text: str) -> bool:
    if not text:
        return False
    for ch in text:
        if "\u0c00" <= ch <= "\u0c7f":
            return True
    return False


def test_has_telugu_script():
    assert has_telugu_script("hello") is False
    assert has_telugu_script("") is False
    # Telugu word (e.g. "namaskaram" in script)
    telugu_word = "\u0c28\u0c2e\u0c38\u0c4d\u0c15\u0c3e\u0c30\u0c02"
    assert has_telugu_script(telugu_word) is True
    assert has_telugu_script("Hello " + telugu_word) is True


def test_clean_for_voice_preserves_telugu():
    """Ensure TTS clean_for_voice does not strip Telugu script."""
    from voice.tts import clean_for_voice
    telugu = "\u0c38\u0c4d\u0c35\u0c3e\u0c17\u0c24\u0c02"  # svagatam
    cleaned = clean_for_voice(telugu)
    assert cleaned == telugu, "Telugu script must be preserved for Sarvam TTS"


@pytest.mark.asyncio
async def test_intent_returns_te_for_telugu_text():
    """When student input contains Telugu script, intent classification should return language te."""
    from agents.orchestrator import _classify_intent_fast, _has_telugu_script
    telugu_input = "\u0c28\u0c2e\u0c38\u0c4d\u0c15\u0c3e\u0c30\u0c02 \u0c1a\u0c46\u0c2f\u0c02\u0c26\u0c3f \u0c2e\u0c40\u0c15\u0c41 \u0c38\u0c02\u0c17\u0c24\u0c3f \u0c0f\u0c24\u0c4d\u0c24\u0c41?"
    assert _has_telugu_script(telugu_input)
    meta = await _classify_intent_fast(telugu_input, "Previous: Student said something.")
    assert meta.get("language") == "te", f"Expected language=te for Telugu input, got {meta.get('language')}"


@pytest.mark.asyncio
async def test_tts_router_uses_sarvam_for_te():
    """When language is te and SARVAM_API_KEY is set, router should use Sarvam."""
    from config import settings
    from voice.tts import TTSRouter, _INDIAN_LANGUAGE_CODES
    assert "te" in _INDIAN_LANGUAGE_CODES
    router = TTSRouter()
    if getattr(settings, "SARVAM_API_KEY", None) and settings.SARVAM_API_KEY.strip():
        assert router._use_sarvam("te") is True
        assert router._use_sarvam("en") is False
    else:
        assert router._use_sarvam("te") is False  # no key → Deepgram fallback
