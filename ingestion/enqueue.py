import json, argparse, os, redis

ap = argparse.ArgumentParser()
ap.add_argument("files", nargs="+")
ap.add_argument("--collection", default="insurance_chunks")
ap.add_argument("--chunk-words", type=int, default=380)  # ~512 tokens
ap.add_argument("--overlap", type=float, default=0.10)
a = ap.parse_args()
r = redis.from_url(os.getenv("REDIS_URL", "redis://localhost:6379/0"))
for f in a.files:
    p = "/data/pdfs/" + os.path.basename(f)  # path inside the container
    r.rpush("ingest_queue", json.dumps({"path": p, "collection": a.collection,
                                        "chunk_words": a.chunk_words, "overlap": a.overlap}))
    print("queued", p)
