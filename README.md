# RAGOps: Insurance Policy Question Answering (UBL Insurers)

A scalable Retrieval-Augmented Generation (RAG) system built for MLOps Assignment 03. It answers questions about UBL motor, home, domestic air travel and international travel policies, cites the source document and page, and abstains when the documents do not contain the answer. The system has an offline ingestion pipeline, an online query pipeline, a Qdrant cluster, and a full monitoring, logging, evaluation, load-testing and fault-testing setup, all deployed with Docker Compose.

**Live monitoring URL (Grafana dashboards and Loki logs):** https://population-pilot-fragrances-depending.trycloudflare.com


![Architecture](docs/architecture.png)

## Contents

1. [Architecture](#architecture)
2. [Prerequisites](#prerequisites)
3. [Setup and deployment](#setup-and-deployment)
4. [Dataset and ingestion](#dataset-and-ingestion)
5. [Scaling](#scaling)
6. [API documentation](#api-documentation)
7. [Monitoring and logging](#monitoring-and-logging)
8. [Evaluation](#evaluation)
9. [Experiments](#experiments)
10. [Load testing](#load-testing)
11. [Fault tests](#fault-tests)
12. [Repository layout](#repository-layout)
13. [Design decisions](#design-decisions)

## Architecture

| Pipeline | Flow |
|---|---|
| Offline (ingestion) | PDFs, Redis queue, ingestion workers (parse, chunk, dedup), embedding service, Qdrant |
| Online (query) | User, nginx load balancer, API gateway, embedding, retrieval (Qdrant), generation (LLM), answer with sources |
| Monitoring | Every service exposes `/metrics` to Prometheus; container JSON logs go through Promtail to Loki; Grafana shows both; cAdvisor reports CPU and memory |

Main services (15 containers): nginx, gateway, embedding, retrieval, generation, mock-llm, ingestion, qdrant1, qdrant2, redis, prometheus, cadvisor, loki, promtail, grafana.

Key choices: Qdrant with 2 nodes, 2 shards and replication factor 2; embedding model `BAAI/bge-small-en-v1.5`; LLM through the Groq API (`openai/gpt-oss-20b`); FastAPI services; Redis queue for ingestion.

## Prerequisites

- Docker Desktop (8 GB RAM recommended; on Windows enable WSL2)
- Git
- Python 3.11 on the host, for the helper scripts: `pip install redis httpx`
- A Groq API key from https://console.groq.com
- For evaluation, load tests and plots: `pip install ragas langchain-groq langchain-huggingface pandas matplotlib locust`

## Setup and deployment

```bash
git clone https://github.com/Saba-Noreen/ragops-insurance.git
cd ragops-insurance
cp .env.example .env          # then edit .env and set GROQ_API_KEY
docker compose up --build -d
docker compose ps             # wait until services are healthy
```

Variables in `.env` (never commit this file):

| Variable | Meaning |
|---|---|
| `GROQ_API_KEY` | Groq API key |
| `LLM_URL` | LLM endpoint. Groq by default. Use `http://mock-llm:8000/v1/chat/completions` for infrastructure load tests, then restart `generation` |
| `LLM_MODEL` | Model name (`openai/gpt-oss-20b`) |
| `GF_ADMIN_PASSWORD` | Grafana admin password |

Stop the stack with `docker compose down` (data volumes are kept).

## Dataset and ingestion

Dataset (UBL Insurers policy wordings, https://ublinsurers.com/media/policy-wordings), stored in `data/pdfs/`:

| File | Policy |
|---|---|
| `ubl_motor.pdf` | Private car policy |
| `ubl_home.pdf` | Home policy and endorsements |
| `ubl_travel_domestic.pdf` | Domestic air travel policy |
| `ubl_travel_international.pdf` | International travel policy |

Ingest the PDFs (queues one job per file for the ingestion workers):

```bash
python ingestion/enqueue.py data/pdfs/*.pdf
curl localhost:6333/collections/insurance_chunks    # points_count should be 92
```

If `redis` is not installed on the host, queue a file from inside the container:

```bash
docker compose exec -T ingestion python - data/pdfs/ubl_home.pdf < ingestion/enqueue.py
```

Behaviour: chunks of 380 words with 10% overlap; metadata `doc_id`, `page`, `section`, `file_hash`, `chunk_idx`; a duplicate file is skipped (`duplicate skipped`); an invalid file is logged and stored in the Redis list `ingest_failed` without stopping the worker. The online pipeline keeps serving queries during ingestion.

## Scaling

```bash
docker compose up -d --scale gateway=2 --scale embedding=3 --scale retrieval=2 --scale generation=2
docker compose up -d --scale ingestion=3
```

nginx re-resolves service names through Docker DNS, so replicas are balanced automatically.

## API documentation

Entry point: `http://localhost:8080` (nginx).

### `POST /query`

```bash
curl -s -X POST localhost:8080/query -H "Content-Type: application/json" \
  -d '{"question":"What risks are covered under the motor insurance policy?"}'
```

Request fields: `question` (required), `top_k` (optional), `collection` (optional, default `insurance_chunks`).

Response:

```json
{
  "answer": "...",
  "abstained": false,
  "sources": [{"doc_id": "ubl_motor", "page": 1, "score": 0.77}],
  "contexts": ["..."],
  "latency_ms": 1200,
  "request_id": "..."
}
```

| Case | Result |
|---|---|
| Question outside the documents (for example "What is the price of Bitcoin today?") | `"abstained": true` and no LLM call |
| More than `MAX_INFLIGHT` (60) requests in flight | HTTP 429 `busy, retry later` |
| A downstream service or the LLM is unavailable | HTTP 503 with a JSON error (after 3 bounded retries for the LLM) |

### Other endpoints

- `GET /health` on every service
- `GET /metrics` on every application service (Prometheus format)

## Monitoring and logging

| Tool | URL |
|---|---|
| Grafana (dashboard "RAG Monitoring", Loki logs) | http://localhost:3000 (login `admin` and `GF_ADMIN_PASSWORD`) |
| Prometheus (targets, alerts) | http://localhost:9090 |
| Qdrant | http://localhost:6333 |

- Dashboard JSON: `monitoring/grafana/dashboard.json` (Grafana: Dashboards, New, Import).
- Logs: Grafana, Explore, Loki, for example `{service="gateway"}` or `{service=~".+"} | json | request_id="<id>"`.
- Alerts (`monitoring/alerts.yml`): HighLatency (P95 above 5 s), HighErrorRate (5xx above 5%), ServiceDown.

## Evaluation

The evaluation set is `eval/questions.jsonl`: 50 questions with page-verified reference answers (fields `id`, `category`, `question`, `reference`, `sources`). Categories: 15 simple, 10 complex, 10 cross-document, 5 exclusions, 5 unanswerable, 5 irrelevant.

```bash
python eval/run_eval.py --out results/baseline_raw.json
python eval/abstention_eval.py --raw results/baseline_raw.json
python eval/ragas_eval.py --raw results/baseline_raw.json --resume --workers 1
```

`run_eval.py` collects answers, contexts, sources and latency from the gateway. `abstention_eval.py` reports correct abstention, false abstention, retrieval hits and latency. `ragas_eval.py` computes faithfulness, answer relevancy, context precision, context recall and answer correctness (the judge LLM runs on Groq, so use small batches to avoid rate limits).

## Experiments

Chunk size, overlap and top-k are varied (256, 512, 1,024 tokens; 0%, 10%, 20%; top-k 3, 5, 10):

```bash
python experiments/run_experiments.py --only c1024,o0,o20,k3,k10 --every 3
```

## Load testing

Locust runs against the nginx entry point. The matrix script scales the services and records Locust statistics and per-container CPU and memory.

```bash
REPLICAS="1 2 4" USERS="1 10 25 50 100" DURATION=90 bash loadtest/run_matrix.sh mock
python loadtest/plot.py
```

Run with the mock LLM first (`LLM_URL` set to the mock service). Real-LLM runs use the Groq endpoint and are limited by the free-tier rate limits; they are reported separately. Results and graphs are in `results/`.

## Fault tests

Seven scenarios are covered: embedding replica failure, Qdrant node failure, LLM API unavailable, invalid document, duplicate document, high concurrent load and unavailable context. A probe script sends one query per second and records status and latency:

```bash
python faulttests/probe.py --label t1_embedding --seconds 90
```

Per-request results are saved in `results/fault/`. The detailed procedure and observed behaviour for each scenario are in the technical report.

## Repository layout

```
common/        shared logging and metrics helpers
embedding/ retrieval/ generation/ gateway/ mock_llm/    online services
ingestion/     worker.py and enqueue.py (offline pipeline)
nginx/         load balancer configuration
monitoring/    Prometheus, alerts, Promtail, Grafana provisioning and dashboard.json
eval/          questions.jsonl and evaluation scripts
experiments/   experiment runner
loadtest/      Locust file, matrix script and plots
faulttests/    fault-test probe
results/       evaluation, load-test and fault-test outputs
data/pdfs/     UBL policy PDFs
tools/         helper scripts used to verify the evaluation questions
docs/          architecture diagram
docker-compose.yml, .env.example, CONTRACT.md
```

## Design decisions

- Stateless services behind nginx and Docker DNS, each scalable on its own.
- Qdrant cluster with 2 nodes, 2 shards and replication factor 2.
- Abstention when the best retrieval score is below `SCORE_THRESHOLD` (0.65), or when the LLM answers `INSUFFICIENT_CONTEXT`.
- Timeouts, bounded retries and backpressure (`MAX_INFLIGHT`) for controlled failure.
- A document title is added to each chunk before embedding, which improved retrieval for the home policy.
- Secrets only in `.env` (ignored by Git); `.env.example` is committed.

## Technical report

The full technical report (architecture, pipelines, monitoring, evaluation, experiments, load tests, fault tests, limitations and improvements) is submitted with the assignment.
