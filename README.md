
## Setup
1. Copy .env.example to .env and add your Groq key.
2. Start: docker compose up --build -d
3. Ingest: docker compose exec -T ingestion python - data/pdfs/*.pdf < ingestion/enqueue.py
4. API: localhost:8080/query , Qdrant: localhost:6333
5. Score threshold: 0.65
6. Mock LLM: set LLM_URL=http://mock-llm:8000/v1/chat/completions in .env, then run docker compose up -d --force-recreate generation
