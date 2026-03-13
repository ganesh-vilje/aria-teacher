"""
FILE: backend/rag/retriever.py

Fast RAG retriever for voice mode.

KEY FIX: The old fallback called get_embedding() on every KB item = 9+ OpenAI
API calls = 3+ seconds of latency before GPT-4o even started.

New approach:
  1. Pinecone (if configured) — single embedding call, fast
  2. Keyword search on built-in KB — zero API calls, instant
  3. Never call get_embedding() in a loop
"""
import logging
import re
from typing import Optional

from config import settings
from .indexer import SCIENCE_KNOWLEDGE, get_embedding

logger = logging.getLogger(__name__)


def _keyword_search(query: str, top_k: int = 2) -> str:
    """
    Fast keyword-based search on the built-in KB.
    Zero API calls — runs in microseconds.
    """
    query_lower = query.lower()
    # Extract meaningful words (skip stop words)
    stop = {"what", "is", "are", "the", "a", "an", "how", "why", "when",
            "where", "tell", "me", "about", "explain", "does", "do", "can",
            "you", "i", "my", "your", "and", "or", "of", "to", "in", "for"}
    words = [w for w in re.findall(r'\b\w+\b', query_lower) if w not in stop and len(w) > 2]

    if not words:
        return ""

    scored = []
    for item in SCIENCE_KNOWLEDGE:
        item_text = (item.get("topic", "") + " " + item.get("text", "")).lower()
        # Score = number of query words found in item
        score = sum(1 for w in words if w in item_text)
        # Bonus for topic match
        topic_lower = item.get("topic", "").lower()
        if any(w in topic_lower for w in words):
            score += 3
        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda x: x[0], reverse=True)

    passages = []
    for score, item in scored[:top_k]:
        passages.append(
            f"[{item['topic'].title()} | {item.get('subject', '')}]\n{item['text']}"
        )

    return "\n\n".join(passages)


async def retrieve_context(
    query: str,
    topic: str = "",
    top_k: int = 2,
    pinecone_index=None,
) -> str:
    """
    Retrieve relevant knowledge passages.

    Fast path (voice mode):
      - Pinecone if available (1 embedding call)
      - Keyword search on built-in KB (0 API calls)

    Never loops over KB items calling get_embedding() — that was the bug.
    """
    # ── Pinecone (if configured) ──────────────────────────────────────────────
    if pinecone_index:
        try:
            query_embedding = await get_embedding(f"{topic} {query}".strip())
            results = pinecone_index.query(
                vector=query_embedding,
                top_k=top_k,
                include_metadata=True,
            )
            passages = []
            for match in results.matches:
                if match.score >= 0.3:
                    meta = match.metadata
                    passages.append(
                        f"[{meta.get('topic', '').title()} | {meta.get('subject', '')}]\n"
                        f"{meta.get('text', '')}"
                    )
            if passages:
                logger.info(f"Pinecone: {len(passages)} passages for '{query[:50]}'")
                return "\n\n".join(passages)
        except Exception as e:
            logger.warning(f"Pinecone failed, using keyword fallback: {e}")

    # ── Keyword search — instant, zero API calls ──────────────────────────────
    full_query = f"{topic} {query}".strip()
    result = _keyword_search(full_query, top_k=top_k)
    if result:
        logger.info(f"Keyword search found context for '{query[:50]}'")
    return result