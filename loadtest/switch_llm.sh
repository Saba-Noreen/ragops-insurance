#!/usr/bin/env bash
# Switch the generation service between the MOCK LLM (for load tests) and the REAL LLM (Groq).
#   bash loadtest/switch_llm.sh mock
#   bash loadtest/switch_llm.sh real
# It edits LLM_URL in your .env and re-creates the generation container. Run it BEFORE loadtest/run_matrix.sh.
# If your .env uses a different variable name, check docker-compose.yml / .env.example and edit KEY below.
set -e
MODE="${1:-mock}"
KEY="LLM_URL"
MOCK_URL="http://mock-llm:8000/v1/chat/completions"
REAL_URL="$(grep -E "^${KEY}=" .env.example | head -1 | cut -d= -f2-)"
[ -z "$REAL_URL" ] && REAL_URL="https://api.groq.com/openai/v1/chat/completions"
if [ "$MODE" = "mock" ]; then URL="$MOCK_URL"; else URL="$REAL_URL"; fi
[ -f .env ] || { echo ".env not found (copy .env.example to .env first)"; exit 1; }
if grep -qE "^${KEY}=" .env; then sed -i "s|^${KEY}=.*|${KEY}=${URL}|" .env; else echo "${KEY}=${URL}" >> .env; fi
echo "${KEY} is now: ${URL}"
[ "$MODE" = "mock" ] && docker compose up -d mock-llm
docker compose up -d --force-recreate generation
echo "generation re-created with mode=${MODE}"
