from __future__ import annotations

import os
import time
from pathlib import Path
from typing import Any

import chromadb
import httpx
from dotenv import load_dotenv

DEFAULT_PERSIST_DIR = "./data/vector_store"
DEFAULT_COLLECTION_NAME = "bi_governance_policies"
DEFAULT_OLLAMA_URL = "http://localhost:11434"
DEFAULT_OLLAMA_MODEL = "llama3.2"
DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_MIN_SIMILARITY = 0.30

ABSTAIN_MARKER = "ABSTAIN:"
ABSTAIN_MESSAGE = (
    "Insufficient information in approved policy documentation to answer this question."
)

SYSTEM_PROMPT = (
    "You are an Enterprise BI Governance & Regulatory Policy Assistant. "
    "Answer the user's question strictly using the provided policy excerpts. "
    "Cite every claim inline using the format [source | section]. "
    "Do not infer, extrapolate, or invent numbers, costs, or rules. "
    f"If the excerpts do not contain enough information to answer, reply ONLY with: "
    f"{ABSTAIN_MARKER} {ABSTAIN_MESSAGE}"
)


class LLMProviderError(RuntimeError):
    """Raised when an upstream LLM provider fails or is unreachable."""


def get_collection_count(
    persist_dir: str | Path | None = None,
    collection_name: str | None = None,
) -> int:
    """Return number of indexed chunks in the target Chroma collection."""
    load_dotenv()
    resolved_persist = str(
        persist_dir or os.getenv("CHROMA_PERSIST_DIR", DEFAULT_PERSIST_DIR)
    )
    resolved_collection = collection_name or os.getenv(
        "CHROMA_COLLECTION_NAME", DEFAULT_COLLECTION_NAME
    )
    if not Path(resolved_persist).exists():
        return 0
    try:
        client = chromadb.PersistentClient(path=resolved_persist)
        collection = client.get_collection(name=resolved_collection)
        return int(collection.count())
    except Exception:
        return 0


def retrieve(
    query: str,
    top_k: int = 3,
    persist_dir: str | Path | None = None,
    collection_name: str | None = None,
) -> list[dict[str, Any]]:
    """Retrieve top-k chunks with cosine similarity scores from ChromaDB."""
    load_dotenv()
    resolved_persist = str(
        persist_dir or os.getenv("CHROMA_PERSIST_DIR", DEFAULT_PERSIST_DIR)
    )
    resolved_collection = collection_name or os.getenv(
        "CHROMA_COLLECTION_NAME", DEFAULT_COLLECTION_NAME
    )

    if not Path(resolved_persist).exists():
        return []

    client = chromadb.PersistentClient(path=resolved_persist)
    try:
        collection = client.get_collection(name=resolved_collection)
    except Exception:
        return []

    count = int(collection.count())
    if count == 0:
        return []

    n_results = max(1, min(top_k, count))
    results = collection.query(
        query_texts=[query],
        n_results=n_results,
        include=["documents", "metadatas", "distances"],
    )

    ids = (results.get("ids") or [[]])[0]
    docs = (results.get("documents") or [[]])[0]
    metas = (results.get("metadatas") or [[]])[0]
    dists = (results.get("distances") or [[]])[0]

    chunks: list[dict[str, Any]] = []
    for chunk_id, doc, meta, dist in zip(ids, docs, metas, dists):
        metadata = meta or {}
        similarity = round(1.0 - float(dist), 4)
        chunks.append(
            {
                "chunk_id": chunk_id,
                "text": doc,
                "source": metadata.get("source", "unknown"),
                "section": metadata.get("section", "unknown"),
                "policy_id": metadata.get("policy_id", "UNKNOWN"),
                "distance": round(float(dist), 4),
                "similarity": similarity,
            }
        )

    return chunks


def _dedupe_citations(chunks: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Keep the highest-similarity citation entry per (source, section)."""
    best: dict[tuple[str, str], dict[str, Any]] = {}
    for chunk in chunks:
        key = (chunk["source"], chunk["section"])
        existing = best.get(key)
        if existing is None or chunk["similarity"] > existing["similarity"]:
            best[key] = {
                "source": chunk["source"],
                "section": chunk["section"],
                "policy_id": chunk["policy_id"],
                "chunk_id": chunk["chunk_id"],
                "similarity": chunk["similarity"],
            }
    return list(best.values())


def _build_context(chunks: list[dict[str, Any]]) -> str:
    blocks = []
    for idx, chunk in enumerate(chunks, start=1):
        blocks.append(
            f"[Excerpt {idx} | {chunk['source']} | {chunk['section']}]\n{chunk['text']}"
        )
    return "\n\n---\n\n".join(blocks)


def _call_ollama(
    messages: list[dict[str, str]],
    model: str,
    base_url: str,
    timeout: float = 60.0,
) -> str:
    endpoint = f"{base_url.rstrip('/')}/api/chat"
    payload = {
        "model": model,
        "messages": messages,
        "stream": False,
        "options": {"temperature": 0},
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(endpoint, json=payload)
            response.raise_for_status()
            data = response.json()
            return str(data["message"]["content"]).strip()
    except (httpx.HTTPError, KeyError, ValueError) as exc:
        raise LLMProviderError(f"Ollama request failed ({endpoint}): {exc}") from exc


def _call_openai(
    messages: list[dict[str, str]],
    model: str,
    api_key: str,
    timeout: float = 60.0,
) -> str:
    if not api_key:
        raise LLMProviderError("OPENAI_API_KEY is not set.")

    endpoint = "https://api.openai.com/v1/chat/completions"
    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0,
    }
    try:
        with httpx.Client(timeout=timeout) as client:
            response = client.post(endpoint, headers=headers, json=payload)
            response.raise_for_status()
            data = response.json()
            return str(data["choices"][0]["message"]["content"]).strip()
    except (httpx.HTTPError, KeyError, IndexError, ValueError) as exc:
        raise LLMProviderError(f"OpenAI request failed: {exc}") from exc


def _extractive_response(chunks: list[dict[str, Any]]) -> str:
    """Return top excerpt directly without calling an LLM (retrieval-only mode)."""
    top = chunks[0]
    lines = top["text"].splitlines()
    body = "\n".join(lines[1:]).strip() if len(lines) > 1 else top["text"].strip()
    return f"{body} [{top['source']} | {top['section']}]"


def answer_query(
    query: str,
    top_k: int = 3,
    min_similarity: float | None = None,
    provider: str | None = None,
    model: str | None = None,
    persist_dir: str | Path | None = None,
    collection_name: str | None = None,
) -> dict[str, Any]:
    """Execute end-to-end grounded RAG query with citations and abstention."""
    load_dotenv()
    start_time = time.perf_counter()

    active_provider = (provider or os.getenv("LLM_PROVIDER", "ollama")).strip().lower()
    if active_provider not in {"ollama", "openai", "extractive"}:
        raise ValueError(
            f"Unsupported LLM_PROVIDER '{active_provider}'. Use 'ollama', 'openai', or 'extractive'."
        )

    threshold = (
        min_similarity
        if min_similarity is not None
        else float(os.getenv("RAG_MIN_SIMILARITY", str(DEFAULT_MIN_SIMILARITY)))
    )

    if active_provider == "ollama":
        active_model = model or os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    elif active_provider == "openai":
        active_model = model or os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    else:
        active_model = "extractive-baseline"

    chunks = retrieve(
        query=query,
        top_k=top_k,
        persist_dir=persist_dir,
        collection_name=collection_name,
    )
    relevant_chunks = [c for c in chunks if c["similarity"] >= threshold]

    if not relevant_chunks:
        latency_ms = (time.perf_counter() - start_time) * 1000
        return {
            "query": query,
            "answer": ABSTAIN_MESSAGE,
            "abstained": True,
            "citations": [],
            "retrieved_chunks": chunks,
            "latency_ms": round(latency_ms, 2),
            "provider": active_provider,
            "model": active_model,
        }

    if active_provider == "extractive":
        raw_answer = _extractive_response(relevant_chunks)
    else:
        context = _build_context(relevant_chunks)
        messages = [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": f"Policy excerpts:\n\n{context}\n\nQuestion: {query}",
            },
        ]
        if active_provider == "ollama":
            base_url = os.getenv("OLLAMA_BASE_URL", DEFAULT_OLLAMA_URL)
            raw_answer = _call_ollama(messages, model=active_model, base_url=base_url)
        else:
            api_key = os.getenv("OPENAI_API_KEY", "")
            raw_answer = _call_openai(messages, model=active_model, api_key=api_key)

    abstained = raw_answer.upper().startswith(ABSTAIN_MARKER)
    if abstained:
        cleaned_answer = raw_answer[len(ABSTAIN_MARKER) :].strip() or ABSTAIN_MESSAGE
        citations: list[dict[str, Any]] = []
    else:
        cleaned_answer = raw_answer
        citations = _dedupe_citations(relevant_chunks)

    latency_ms = (time.perf_counter() - start_time) * 1000
    return {
        "query": query,
        "answer": cleaned_answer,
        "abstained": abstained,
        "citations": citations,
        "retrieved_chunks": chunks,
        "latency_ms": round(latency_ms, 2),
        "provider": active_provider,
        "model": active_model,
    }
