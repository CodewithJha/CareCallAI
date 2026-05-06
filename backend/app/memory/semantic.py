"""Optional semantic memory via Upstash Vector + Gemini embeddings."""

from typing import Any

import httpx

from app.config import get_settings


async def embed_text(text: str) -> list[float] | None:
    settings = get_settings()
    key = settings.gemini_api_key
    if not key:
        return None
    url = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "text-embedding-004:embedContent"
        f"?key={key}"
    )
    payload = {"model": "models/text-embedding-004", "content": {"parts": [{"text": text}]}}
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(url, json=payload)
        r.raise_for_status()
        data = r.json()
    emb = data.get("embedding") or {}
    vec = emb.get("values") if isinstance(emb, dict) else None
    return vec


async def vector_upsert(
    *,
    id: str,
    vector: list[float],
    metadata: dict[str, Any],
) -> None:
    settings = get_settings()
    base = settings.upstash_vector_rest_url.rstrip("/")
    token = settings.upstash_vector_rest_token
    if not base or not token:
        return
    async with httpx.AsyncClient(timeout=30.0) as client:
        await client.post(
            f"{base}/upsert",
            headers={"Authorization": f"Bearer {token}"},
            json={"vectors": [{"id": id, "vector": vector, "metadata": metadata}]},
        )


async def vector_query(*, vector: list[float], top_k: int = 3) -> list[dict[str, Any]]:
    settings = get_settings()
    base = settings.upstash_vector_rest_url.rstrip("/")
    token = settings.upstash_vector_rest_token
    if not base or not token:
        return []
    async with httpx.AsyncClient(timeout=30.0) as client:
        r = await client.post(
            f"{base}/query",
            headers={"Authorization": f"Bearer {token}"},
            json={"vector": vector, "topK": top_k, "includeMetadata": True},
        )
        r.raise_for_status()
        data = r.json()
    return list(data.get("result") or [])
