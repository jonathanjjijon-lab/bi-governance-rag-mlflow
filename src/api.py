from __future__ import annotations

import os

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from src.ingest import ingest_policies
from src.rag_pipeline import (
    DEFAULT_OLLAMA_MODEL,
    DEFAULT_OPENAI_MODEL,
    LLMProviderError,
    answer_query,
    get_collection_count,
)

app = FastAPI(
    title="BI Governance RAG Assistant",
    version="0.1.0",
    description=(
        "Grounded RAG service for synthetic banking & BI governance policies "
        "with verifiable source citations."
    ),
)


class QueryRequest(BaseModel):
    question: str = Field(..., min_length=1, max_length=2000)
    top_k: int = Field(default=3, ge=1, le=10)


class Citation(BaseModel):
    source: str
    section: str
    policy_id: str
    chunk_id: str
    similarity: float


class QueryResponse(BaseModel):
    query: str
    answer: str
    abstained: bool
    citations: list[Citation]
    latency_ms: float
    provider: str
    model: str


class HealthResponse(BaseModel):
    status: str
    collection_name: str
    indexed_chunks: int
    provider: str
    model: str


class IngestRequest(BaseModel):
    chunk_size: int = Field(default=700, ge=100, le=4000)
    chunk_overlap: int = Field(default=100, ge=0, le=1000)
    reset: bool = True


class IngestResponse(BaseModel):
    files_processed: int
    chunks_indexed: int
    collection_name: str
    persist_dir: str


def _active_provider_and_model() -> tuple[str, str]:
    provider = os.getenv("LLM_PROVIDER", "ollama").strip().lower()
    if provider == "ollama":
        return provider, os.getenv("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL)
    if provider == "openai":
        return provider, os.getenv("OPENAI_MODEL", DEFAULT_OPENAI_MODEL)
    return provider, "extractive-baseline"


@app.get("/health", response_model=HealthResponse)
def health_check() -> HealthResponse:
    collection_name = os.getenv("CHROMA_COLLECTION_NAME", "bi_governance_policies")
    indexed = get_collection_count(collection_name=collection_name)
    provider, model = _active_provider_and_model()
    return HealthResponse(
        status="ok" if indexed > 0 else "needs_ingestion",
        collection_name=collection_name,
        indexed_chunks=indexed,
        provider=provider,
        model=model,
    )


@app.post("/ingest", response_model=IngestResponse)
def trigger_ingest(payload: IngestRequest) -> IngestResponse:
    try:
        summary = ingest_policies(
            chunk_size=payload.chunk_size,
            chunk_overlap=payload.chunk_overlap,
            reset=payload.reset,
        )
        return IngestResponse(**summary)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.post("/query", response_model=QueryResponse)
def query_policies(payload: QueryRequest) -> QueryResponse:
    if get_collection_count() == 0:
        raise HTTPException(
            status_code=503,
            detail="Vector store is empty. Run 'python -m src.ingest' or POST /ingest first.",
        )
    try:
        result = answer_query(query=payload.question, top_k=payload.top_k)
        return QueryResponse(
            query=result["query"],
            answer=result["answer"],
            abstained=result["abstained"],
            citations=[Citation(**c) for c in result["citations"]],
            latency_ms=result["latency_ms"],
            provider=result["provider"],
            model=result["model"],
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except LLMProviderError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc
