from __future__ import annotations

import argparse
import json
import math
import os
import re
from pathlib import Path
from typing import Any

import chromadb
import mlflow
from dotenv import load_dotenv

from src.ingest import DEFAULT_PERSIST_DIR, DEFAULT_POLICIES_DIR, ingest_policies
from src.rag_pipeline import DEFAULT_MIN_SIMILARITY, answer_query

DEFAULT_DATASET_PATH = "tests/eval_dataset.json"
DEFAULT_EXPERIMENT = "bi-governance-rag-eval"

DEFAULT_CONFIGS: list[dict[str, Any]] = [
    {"name": "small_chunks_k2", "chunk_size": 400, "chunk_overlap": 60, "top_k": 2},
    {"name": "balanced_chunks_k3", "chunk_size": 700, "chunk_overlap": 100, "top_k": 3},
    {"name": "large_chunks_k4", "chunk_size": 1200, "chunk_overlap": 150, "top_k": 4},
]

STOPWORDS = {
    "the",
    "and",
    "for",
    "with",
    "from",
    "that",
    "this",
    "are",
    "was",
    "were",
    "have",
    "has",
    "not",
    "but",
    "only",
    "all",
    "any",
    "into",
    "upon",
}


def _normalize_tracking_uri(raw_uri: str) -> str:
    if "://" in raw_uri or raw_uri.startswith(("file:", "sqlite:")):
        return raw_uri
    return Path(raw_uri).resolve().as_uri()


def _token_recall(expected: str, predicted: str) -> float:
    expected_tokens = {
        tok
        for tok in re.findall(r"[a-z0-9]{3,}", expected.lower())
        if tok not in STOPWORDS
    }
    if not expected_tokens:
        return 0.0
    predicted_tokens = set(re.findall(r"[a-z0-9]{3,}", predicted.lower()))
    return len(expected_tokens & predicted_tokens) / len(expected_tokens)


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, math.ceil((pct / 100.0) * len(ordered)) - 1)
    return ordered[idx]


def run_evaluation(
    dataset_path: str | Path = DEFAULT_DATASET_PATH,
    policies_dir: str | Path = DEFAULT_POLICIES_DIR,
    experiment_name: str = DEFAULT_EXPERIMENT,
    provider: str | None = None,
    min_similarity: float | None = None,
) -> list[dict[str, Any]]:
    """Run all benchmark configs, log metrics and artifacts to MLflow, return summaries."""
    load_dotenv()

    tracking_uri = _normalize_tracking_uri(
        os.getenv("MLFLOW_TRACKING_URI", "sqlite:///mlflow.db")
    )
    mlflow.set_tracking_uri(tracking_uri)
    mlflow.set_experiment(experiment_name)

    eval_items = json.loads(Path(dataset_path).read_text(encoding="utf-8"))
    persist_dir = os.getenv("CHROMA_PERSIST_DIR", DEFAULT_PERSIST_DIR)
    threshold = (
        min_similarity
        if min_similarity is not None
        else float(os.getenv("RAG_MIN_SIMILARITY", str(DEFAULT_MIN_SIMILARITY)))
    )
    active_provider = (provider or os.getenv("LLM_PROVIDER", "ollama")).strip().lower()

    summaries: list[dict[str, Any]] = []

    for cfg in DEFAULT_CONFIGS:
        eval_collection = f"eval_{cfg['name']}"
        client = chromadb.PersistentClient(path=str(persist_dir))

        try:
            ingest_info = ingest_policies(
                policies_dir=policies_dir,
                persist_dir=persist_dir,
                collection_name=eval_collection,
                chunk_size=cfg["chunk_size"],
                chunk_overlap=cfg["chunk_overlap"],
                reset=True,
            )

            answerable_count = 0
            abstain_count = 0
            source_hits = 0
            section_hits = 0
            mrr_total = 0.0
            abstention_correct = 0
            false_abstentions = 0
            latencies: list[float] = []
            token_recalls: list[float] = []
            item_reports: list[dict[str, Any]] = []

            for item in eval_items:
                result = answer_query(
                    query=item["question"],
                    top_k=cfg["top_k"],
                    min_similarity=threshold,
                    provider=active_provider,
                    persist_dir=persist_dir,
                    collection_name=eval_collection,
                )
                latencies.append(result["latency_ms"])
                chunks = result["retrieved_chunks"]

                row: dict[str, Any] = {
                    "id": item["id"],
                    "question": item["question"],
                    "expected_abstain": item["expected_abstain"],
                    "predicted_abstain": result["abstained"],
                    "top_similarity": chunks[0]["similarity"] if chunks else 0.0,
                    "latency_ms": result["latency_ms"],
                    "answer": result["answer"],
                    "retrieved": [
                        {
                            "source": c["source"],
                            "section": c["section"],
                            "similarity": c["similarity"],
                        }
                        for c in chunks
                    ],
                }

                if item["expected_abstain"]:
                    abstain_count += 1
                    if result["abstained"]:
                        abstention_correct += 1
                else:
                    answerable_count += 1
                    if result["abstained"]:
                        false_abstentions += 1

                    exp_source = item["expected_source"]
                    exp_section = item["expected_section"]

                    src_hit = any(c["source"] == exp_source for c in chunks)
                    sec_rank = next(
                        (
                            rank
                            for rank, c in enumerate(chunks, start=1)
                            if c["source"] == exp_source and c["section"] == exp_section
                        ),
                        None,
                    )
                    if src_hit:
                        source_hits += 1
                    if sec_rank is not None:
                        section_hits += 1
                        mrr_total += 1.0 / sec_rank

                    recall = _token_recall(item["expected_answer"], result["answer"])
                    token_recalls.append(recall)
                    row["source_hit"] = src_hit
                    row["section_hit"] = sec_rank is not None
                    row["token_recall"] = round(recall, 4)

                item_reports.append(row)

            metrics = {
                "source_hit_rate": round(
                    source_hits / max(answerable_count, 1), 4
                ),
                "section_hit_rate": round(
                    section_hits / max(answerable_count, 1), 4
                ),
                "mrr": round(mrr_total / max(answerable_count, 1), 4),
                "abstention_accuracy": round(
                    abstention_correct / max(abstain_count, 1), 4
                ),
                "false_abstention_rate": round(
                    false_abstentions / max(answerable_count, 1), 4
                ),
                "avg_token_recall": round(
                    sum(token_recalls) / max(len(token_recalls), 1), 4
                ),
                "avg_latency_ms": round(
                    sum(latencies) / max(len(latencies), 1), 2
                ),
                "p95_latency_ms": round(_percentile(latencies, 95), 2),
            }

            with mlflow.start_run(run_name=cfg["name"]) as run:
                mlflow.log_params(
                    {
                        "chunk_size": cfg["chunk_size"],
                        "chunk_overlap": cfg["chunk_overlap"],
                        "top_k": cfg["top_k"],
                        "min_similarity": threshold,
                        "provider": active_provider,
                        "chunks_indexed": ingest_info["chunks_indexed"],
                    }
                )
                mlflow.log_metrics(metrics)
                mlflow.log_dict(
                    {"config": cfg, "metrics": metrics, "results": item_reports},
                    f"eval_results_{cfg['name']}.json",
                )
                run_id = run.info.run_id[:8]

            summaries.append(
                {
                    "run_id": run_id,
                    "name": cfg["name"],
                    "chunk_cfg": f"{cfg['chunk_size']} / {cfg['chunk_overlap']}",
                    "top_k": cfg["top_k"],
                    **metrics,
                }
            )
        finally:
            try:
                client.delete_collection(name=eval_collection)
            except Exception:
                pass

    return summaries


def _print_markdown_table(summaries: list[dict[str, Any]]) -> None:
    print(
        "\n| Run ID | Config | Chunk / Overlap | Top-K | Source Hit | Section Hit | MRR | Abstain Acc | Avg Latency (ms) |"
    )
    print("| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |")
    for row in summaries:
        print(
            f"| `{row['run_id']}` | `{row['name']}` | {row['chunk_cfg']} | "
            f"{row['top_k']} | {row['source_hit_rate']:.2f} | "
            f"{row['section_hit_rate']:.2f} | {row['mrr']:.2f} | "
            f"{row['abstention_accuracy']:.2f} | {row['avg_latency_ms']:.1f} |"
        )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Evaluate chunking and retrieval configs and log runs to MLflow."
    )
    parser.add_argument("--dataset", default=DEFAULT_DATASET_PATH)
    parser.add_argument("--policies-dir", default=DEFAULT_POLICIES_DIR)
    parser.add_argument("--experiment", default=DEFAULT_EXPERIMENT)
    parser.add_argument("--min-similarity", type=float, default=None)
    parser.add_argument("--provider", default=None)
    parser.add_argument(
        "--retrieval-only",
        action="store_true",
        help="Use extractive mode (no LLM call required).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    args = _parse_args()
    chosen_provider = "extractive" if args.retrieval_only else args.provider
    results = run_evaluation(
        dataset_path=args.dataset,
        policies_dir=args.policies_dir,
        experiment_name=args.experiment,
        provider=chosen_provider,
        min_similarity=args.min_similarity,
    )
    _print_markdown_table(results)
