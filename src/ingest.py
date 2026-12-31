from __future__ import annotations

import argparse
import os
import re
from pathlib import Path
from typing import Any

import chromadb
from dotenv import load_dotenv

DEFAULT_POLICIES_DIR = "data/sample_policies"
DEFAULT_PERSIST_DIR = "./data/vector_store"
DEFAULT_COLLECTION_NAME = "bi_governance_policies"
POLICY_ID_PATTERN = re.compile(r"\*\*Policy ID:\*\*\s*([A-Za-z0-9\-_]+)")


def _split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[str]:
    """Split text into overlapping chunks, preferring paragraph or word breaks."""
    cleaned = text.strip()
    if not cleaned:
        return []
    if len(cleaned) <= chunk_size:
        return [cleaned]

    chunks: list[str] = []
    start = 0
    length = len(cleaned)
    min_break_offset = chunk_size // 2

    while start < length:
        end = min(start + chunk_size, length)
        if end < length:
            break_at = cleaned.rfind("\n\n", start, end)
            if break_at <= start + min_break_offset:
                break_at = cleaned.rfind(" ", start, end)
            if break_at > start + min_break_offset:
                end = break_at

        chunk = cleaned[start:end].strip()
        if chunk:
            chunks.append(chunk)

        if end >= length:
            break

        start = max(end - chunk_overlap, start + 1)

    return chunks


def parse_markdown_sections(raw_text: str) -> tuple[str, list[tuple[str, str]]]:
    """Extract policy ID and (section_title, section_body) tuples from Markdown."""
    normalized = raw_text.replace("\r\n", "\n")
    match = POLICY_ID_PATTERN.search(normalized)
    policy_id = match.group(1) if match else "UNKNOWN"

    parts = re.split(r"(?m)^##\s+", normalized)
    sections: list[tuple[str, str]] = []

    for part in parts[1:]:
        header, _, body = part.partition("\n")
        title = header.strip()
        content = body.strip()
        if title and content:
            sections.append((title, content))

    if not sections and normalized.strip():
        sections.append(("General", normalized.strip()))

    return policy_id, sections


def load_and_chunk_policies(
    policies_dir: str | Path,
    chunk_size: int = 700,
    chunk_overlap: int = 100,
) -> tuple[int, list[str], list[str], list[dict[str, Any]]]:
    """Load Markdown policy files and build chunk IDs, texts, and metadata."""
    if chunk_size <= 0:
        raise ValueError("chunk_size must be greater than 0.")
    if not (0 <= chunk_overlap < chunk_size):
        raise ValueError("chunk_overlap must satisfy 0 <= chunk_overlap < chunk_size.")

    base_path = Path(policies_dir)
    if not base_path.exists():
        raise FileNotFoundError(f"Policies directory not found: {base_path}")

    md_files = sorted(base_path.glob("*.md"))
    if not md_files:
        raise FileNotFoundError(f"No Markdown files found in: {base_path}")

    ids: list[str] = []
    documents: list[str] = []
    metadatas: list[dict[str, Any]] = []

    for md_file in md_files:
        raw_text = md_file.read_text(encoding="utf-8")
        policy_id, sections = parse_markdown_sections(raw_text)
        chunk_idx = 0

        for section_title, section_body in sections:
            for chunk_text in _split_text(section_body, chunk_size, chunk_overlap):
                chunk_id = f"{md_file.stem}__{chunk_idx}"
                enriched_text = (
                    f"[Source: {md_file.name} | Policy: {policy_id} | "
                    f"Section: {section_title}]\n{chunk_text}"
                )
                ids.append(chunk_id)
                documents.append(enriched_text)
                metadatas.append(
                    {
                        "source": md_file.name,
                        "policy_id": policy_id,
                        "section": section_title,
                        "chunk_index": chunk_idx,
                    }
                )
                chunk_idx += 1

    return len(md_files), ids, documents, metadatas


def ingest_policies(
    policies_dir: str | Path = DEFAULT_POLICIES_DIR,
    persist_dir: str | Path | None = None,
    collection_name: str | None = None,
    chunk_size: int = 700,
    chunk_overlap: int = 100,
    reset: bool = True,
) -> dict[str, Any]:
    """Chunk policy documents and persist embeddings in ChromaDB."""
    load_dotenv()

    resolved_persist = Path(
        persist_dir or os.getenv("CHROMA_PERSIST_DIR", DEFAULT_PERSIST_DIR)
    )
    resolved_collection = collection_name or os.getenv(
        "CHROMA_COLLECTION_NAME", DEFAULT_COLLECTION_NAME
    )

    files_processed, ids, documents, metadatas = load_and_chunk_policies(
        policies_dir=policies_dir,
        chunk_size=chunk_size,
        chunk_overlap=chunk_overlap,
    )

    resolved_persist.mkdir(parents=True, exist_ok=True)
    client = chromadb.PersistentClient(path=str(resolved_persist))

    if reset:
        try:
            client.delete_collection(name=resolved_collection)
        except Exception:
            pass

    collection = client.get_or_create_collection(
        name=resolved_collection,
        metadata={"hnsw:space": "cosine"},
    )
    collection.upsert(ids=ids, documents=documents, metadatas=metadatas)

    return {
        "files_processed": files_processed,
        "chunks_indexed": len(ids),
        "collection_name": resolved_collection,
        "persist_dir": str(resolved_persist),
    }


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Ingest synthetic BI governance Markdown policies into ChromaDB."
    )
    parser.add_argument("--policies-dir", default=DEFAULT_POLICIES_DIR)
    parser.add_argument("--persist-dir", default=None)
    parser.add_argument("--collection-name", default=None)
    parser.add_argument("--chunk-size", type=int, default=700)
    parser.add_argument("--chunk-overlap", type=int, default=100)
    parser.add_argument("--no-reset", action="store_true")
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    summary = ingest_policies(
        policies_dir=args.policies_dir,
        persist_dir=args.persist_dir,
        collection_name=args.collection_name,
        chunk_size=args.chunk_size,
        chunk_overlap=args.chunk_overlap,
        reset=not args.no_reset,
    )
    print(f"Ingestion complete: {summary}")
