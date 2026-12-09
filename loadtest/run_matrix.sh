#!/usr/bin/env bash
# Load test matrix. Run in Git Bash from the repo root.
#   bash loadtest/switch_llm.sh mock                     # first: use the mock LLM
#   bash loadtest/run_matrix.sh mock                      # full matrix (about 30 minutes)
#   REPLICAS="1" USERS="1" DURATION=30 bash loadtest/run_matrix.sh mock       # tiny test first!
#   bash loadtest/switch_llm.sh real
#   REPLICAS="1 2" USERS="1 10" DURATION=60 bash loadtest/run_matrix.sh real  # small real-LLM run
# Output: results/load/<mode>_r<replicas>_u<users>_stats.csv  and  ..._docker.csv (CPU/memory samples)
MODE="${1:-mock}"
REPLICAS="${REPLICAS:-1 2 4}"
USERS="${USERS:-1 10 25 50 100}"
DURATION="${DURATION:-90}"
HOST="${HOST:-http://localhost:8080}"
OUT="results/load"
mkdir -p "$OUT"

for R in $REPLICAS; do
  echo "=== replicas = $R ==="
  docker compose up -d --scale gateway=$R --scale embedding=$R --scale retrieval=$R --scale generation=$R
  for i in $(seq 1 30); do curl -sf "$HOST/health" >/dev/null && break; sleep 5; done
  sleep 15   # give new replicas time to load the embedding model
  curl -s -X POST "$HOST/query" -H "Content-Type: application/json" \
       -d '{"question":"What risks are covered under the motor insurance policy?"}' >/dev/null   # warm-up
  for U in $USERS; do
    SPAWN=$(( U > 10 ? 10 : U ))
    TAG="${MODE}_r${R}_u${U}"
    echo "--- $TAG ---"
    rm -f "$OUT/${TAG}_docker.csv"
    ( while true; do
        ts=$(date +%s)
        docker stats --no-stream --format "{{.Name}},{{.CPUPerc}},{{.MemUsage}}" | sed "s/^/$ts,/" >> "$OUT/${TAG}_docker.csv"
        sleep 3
      done ) &
    SAMPLER=$!
    python -m locust -f loadtest/locustfile.py --headless -u "$U" -r "$SPAWN" -t "${DURATION}s" \
           --host "$HOST" --csv "$OUT/$TAG" --only-summary
    kill $SAMPLER 2>/dev/null; wait $SAMPLER 2>/dev/null
    sleep 10   # cool down
  done
done
echo "Finished. Now run:  python loadtest/plot.py"
