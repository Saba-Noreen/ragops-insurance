#!/usr/bin/env python3
"""
experiments/run_experiments.py - runs the experiment configs one after another:
  (1) ingest the PDFs into a new collection with that chunk size / overlap (if the collection does not exist yet)
  (2) run_eval.py on a question subset  (3) ragas_eval.py   -> results/<name>_raw.json and results/<name>_ragas.csv
Finally builds the comparison table (eval/summarize.py).

  python experiments/run_experiments.py --list                      # show the configs
  python experiments/run_experiments.py --only c256 --every 4       # ONE config, small subset (test first)
  python experiments/run_experiments.py --every 2                   # all configs on every 2nd question
  python experiments/run_experiments.py --skip-ragas                # only retrieval/abstention/latency (no judge LLM)

Edit CONFIGS below if A's default chunk size is different. Chunk size is given in WORDS (about 0.75 x tokens).
Check which flags A's ingestion/enqueue.py supports:
  docker compose exec -T ingestion python - --help < ingestion/enqueue.py
"""
import argparse, glob, os, subprocess, sys, time
import httpx

BASELINE_COLLECTION = "insurance_chunks"
CONFIGS = [
    # name,      collection,           chunk_words, overlap, top_k
    dict(name="baseline", collection=BASELINE_COLLECTION, chunk_words=None, overlap=None, top_k=5),
    dict(name="c256",  collection="c256_o10",  chunk_words=190, overlap=0.10, top_k=5),
    dict(name="c1024", collection="c1024_o10", chunk_words=770, overlap=0.10, top_k=5),
    dict(name="o0",    collection="c512_o0",   chunk_words=380, overlap=0.00, top_k=5),
    dict(name="o20",   collection="c512_o20",  chunk_words=380, overlap=0.20, top_k=5),
    dict(name="k3",    collection=BASELINE_COLLECTION, chunk_words=None, overlap=None, top_k=3),
    dict(name="k10",   collection=BASELINE_COLLECTION, chunk_words=None, overlap=None, top_k=10),
]
PY = sys.executable


def run(cmd, **kw):
    print("\n$", " ".join(cmd), flush=True)
    return subprocess.run(cmd, **kw)


def points(qdrant, col):
    try:
        r = httpx.get(f"{qdrant}/collections/{col}", timeout=10)
        return r.json()["result"]["points_count"] if r.status_code == 200 else None
    except Exception:
        return None


def ingest(cfg, qdrant, stable):
    col = cfg["collection"]
    if points(qdrant, col):
        print(f"collection {col} already has {points(qdrant, col)} chunks, skipping ingestion")
        return True
    pdfs = [p.replace("\\", "/") for p in sorted(glob.glob("data/pdfs/*.pdf")) if not os.path.basename(p).lower().startswith("bad")]
    cmd = ["docker", "compose", "exec", "-T", "ingestion", "python", "-", "--collection", col,
           "--chunk-words", str(cfg["chunk_words"]), "--overlap", str(cfg["overlap"])] + pdfs
    with open("ingestion/enqueue.py", "rb") as f:
        if run(cmd, stdin=f).returncode != 0:
            print("ingestion command failed (check flags with --help, see the top of this file)")
            return False
    print("waiting for ingestion to finish (chunk count must stay the same for", stable, "seconds)...")
    last, same_since, t0 = -1, time.time(), time.time()
    while time.time() - t0 < 1800:
        n = points(qdrant, col) or 0
        if n != last:
            last, same_since = n, time.time()
            print(f"  {col}: {n} chunks", flush=True)
        elif n > 0 and time.time() - same_since >= stable:
            return True
        time.sleep(5)
    print("timed out waiting for ingestion")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="comma separated config names")
    ap.add_argument("--every", type=int, default=2, help="use every N-th question")
    ap.add_argument("--sleep", type=float, default=4)
    ap.add_argument("--stable", type=int, default=30)
    ap.add_argument("--qdrant", default="http://localhost:6333")
    ap.add_argument("--skip-ingest", action="store_true")
    ap.add_argument("--skip-ragas", action="store_true")
    ap.add_argument("--force", action="store_true", help="redo configs that already have result files")
    ap.add_argument("--list", action="store_true")
    a = ap.parse_args()
    if a.list:
        for c in CONFIGS:
            print(c)
        return
    chosen = [c for c in CONFIGS if not a.only or c["name"] in a.only.split(",")]
    os.makedirs("results", exist_ok=True)
    for cfg in chosen:
        n = cfg["name"]
        raw, rag = f"results/{n}_raw.json", f"results/{n}_ragas.csv"
        print(f"\n################ {n}: {cfg}")
        if cfg["chunk_words"] and not a.skip_ingest and not ingest(cfg, a.qdrant, a.stable):
            print("skipping", n)
            continue
        if a.force or not os.path.exists(raw):
            cmd = [PY, "eval/run_eval.py", "--out", raw, "--collection", cfg["collection"], "--top-k", str(cfg["top_k"]),
                   "--every", str(a.every), "--sleep", str(a.sleep)]
            if os.path.exists(raw):
                cmd.append("--resume")
            run(cmd)
        else:
            print("raw results exist, skipping run_eval (use --force to redo)")
        if not a.skip_ragas and (a.force or not os.path.exists(rag)):
            run([PY, "eval/ragas_eval.py", "--raw", raw, "--out", rag, "--resume"])
    run([PY, "eval/summarize.py"])


if __name__ == "__main__":
    main()
