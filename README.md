# Regulatory Policy & BI Governance RAG Assistant

A containerized Retrieval-Augmented Generation (RAG) service designed for **regulated banking and enterprise BI environments**. It answers governance, RBAC, and regulatory compliance questions strictly from approved policy documentation, returning **verifiable source citations**, with **MLflow experiment tracking** for retrieval quality, latency, and chunking strategy evaluation.

> **Disclaimer:** All sample documents and datasets in this repository are **synthetic or publicly available templates**. No proprietary, institutional, or customer data is included.

---

## Why This Project Exists

Generic LLM demos are easy to build and hard to trust in regulated industries. When analysts or platform engineers ask about **data lifecycle governance (`Dev -> Test -> Prod`)**, **role-based access control (RBAC)**, or **reporting SLAs**, hallucinated answers are unacceptable.

This project demonstrates how to engineer a **traceable, reproducible, and auditable** RAG pipeline suitable for enterprise BI and risk-controlled teams:

- **Grounded Answers with Citations:** Every response references source document names and section chunks.
- **MLflow Experiment Tracking:** Compares chunk sizes, overlap, embedding models, top-k retrieval values, latency, and citation hit-rate across runs.
- **Reproducible Deployment:** Packaged via Docker and Docker Compose (FastAPI inference service + MLflow tracking UI).

---

## Architecture Overview

```text
[Synthetic Governance & Regulatory Docs (.md/.pdf)]
                        │
                        ▼
          [src/ingest.py]  ──► Chunking + Metadata Tagging ──► [Local Vector Store]
                                                                       │
[User Query] ──► [FastAPI /query] ──► [src/rag_pipeline.py] ◄──────────┘
                                                │
                         Grounded Answer + Source Citations
                                                │
                                                ▼
                    [src/evaluate.py] ──► [MLflow Tracking Server]
                     (chunking params, latency, hit-rate, faithfulness)
```

---

## Tech Stack

- **Language:** Python 3.11+
- **API:** FastAPI + Uvicorn
- **Retrieval & LLM Layer:** Local vector store + configurable LLM provider (local Ollama or API-based via `.env`)
- **Experiment Tracking / LLMOps:** MLflow
- **Containerization:** Docker & Docker Compose

---

## Repository Structure

```text
├── data/sample_policies/   # Synthetic BI governance, RBAC & SLA docs
├── src/
│   ├── ingest.py           # Document parsing, chunking, indexing
│   ├── rag_pipeline.py     # Retrieval and cited response synthesis
│   ├── evaluate.py         # Automated evaluation logged to MLflow
│   └── api.py              # REST API endpoints (/query, /health)
├── tests/eval_dataset.json # Synthetic Q&A benchmark set
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── .env.example
```

---

## Quickstart (Planned Setup)

```bash
git clone [https://github.com/jonathanjjijon-lab/bi-governance-rag-mlflow.git](https://github.com/jonathanjjijon-lab/bi-governance-rag-mlflow.git)
cd bi-governance-rag-mlflow
cp .env.example .env
docker compose up --build
```

- API docs: `http://localhost:8000/docs`
- MLflow UI: `http://localhost:5000`

---

## Evaluation Metrics (MLflow Tracking)

| Run ID | Chunk Size / Overlap | Top-K | Retrieval Hit-Rate | Avg Latency (ms) | Notes |
| :--- | :---: | :---: | :---: | :---: | :--- |
| `baseline` | TBD | TBD | TBD | TBD | Initial baseline run scheduled (Week 2) |

---

## Roadmap

- [x] Architecture definition & repository setup
- [ ] Add synthetic BI governance & RBAC policy corpus (`data/sample_policies/`)
- [ ] Implement ingestion, chunking & cited RAG pipeline
- [ ] Add MLflow evaluation script comparing 3 chunking/retrieval configs
- [ ] Containerize API + MLflow server via Docker Compose

---

## Author

**Jonathan Jijón** — Senior BI & Data Platform Engineer | M.Sc. in AI Candidate  
Connect on [LinkedIn](https://www.linkedin.com/in/jonathan-jijon) | Quito, Ecuador (UTC-5)

## Empirical Evaluation (MLflow Retrieval Baseline)

Evaluated locally using ChromaDB (`all-MiniLM-L6-v2`, cosine distance) and MLflow (`sqlite:///mlflow.db`) across 3 chunking configurations on `tests/eval_dataset.json` (9 answerable policy queries + 1 out-of-scope abstention check, `min_similarity=0.30`, `--retrieval-only`):

| Run ID | Config | Chunk / Overlap | Top-K | Source Hit | Section Hit | MRR | Abstain Acc (Retrieval-Only) | Avg Latency (ms) |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: |
| `59b658aa` | `small_chunks_k2` | 400 / 60 | 2 | 1.00 | 1.00 | 1.00 | 0.00 | 116.8 |
| `7a857f56` | `balanced_chunks_k3` | 700 / 100 | 3 | 1.00 | 1.00 | 0.94 | 0.00 | 118.1 |
| `17ce7a3a` | `large_chunks_k4` | 1200 / 150 | 4 | 1.00 | 1.00 | 0.94 | 0.00 | 120.2 |

### Key LLMOps Finding: Why Cosine Thresholding Alone Is Insufficient
Inspecting per-query similarities on the top configuration (`small_chunks_k2`) revealed an overlap between domain-adjacent unanswerable queries and answerable queries:
- **Answerable queries (`eval_01`–`eval_09`):** `0.4010`–`0.6782` (lowest: `eval_02` at `0.4010`).
- **Out-of-scope query (`eval_10`, BI software monthly cost):** `0.4639` due to shared entity/domain vocabulary (*Meridian Regulated Bank*, *BI*, *licensing*).

Because no single dense-similarity cutoff cleanly separates `0.4010` from `0.4639` without introducing false abstentions, the pipeline uses a **two-stage guardrail**: a conservative similarity floor (`0.30`) to filter clear off-topic noise, paired with grounded LLM generation instructed to emit `ABSTAIN:` when retrieved excerpts lack direct evidence.
