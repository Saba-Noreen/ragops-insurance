#!/usr/bin/env python3
"""
eval/run_eval.py  - send eval questions to the gateway and save answers, retrieved contexts, latency.

Examples
  python eval/run_eval.py --every 5 --out results/dryrun_raw.json          # quick dry run (every 5th question)
  python eval/run_eval.py --out results/baseline_raw.json                   # full baseline
  python eval/run_eval.py --collection c256_o10 --top-k 5 --out results/c256_raw.json
  python eval/run_eval.py --resume --out results/baseline_raw.json          # continue after a crash / 429

Rate limits: it waits --sleep seconds between questions and retries 429/5xx with backoff.
The output file is rewritten after every question, so nothing is lost if it stops.
"""
import argparse, json, os, sys, time
import httpx


def ask(client, api, payload, tries, backoff):
    err, status = None, None
    for attempt in range(1, tries + 1):
        t0 = time.time()
        try:
            r = client.post(api, json=payload, timeout=120)
            lat = time.time() - t0
            status = r.status_code
            if status == 200:
                return r.json(), status, lat, attempt, None
            err = f"HTTP {status}: {r.text[:200]}"
            try:
                wait = float(r.headers.get("retry-after", 0) or 0)
            except ValueError:
                wait = 0.0
            retry = status in (429, 500, 502, 503, 504)
        except (httpx.HTTPError, ValueError) as e:
            status, err, wait, retry = None, f"{type(e).__name__}: {e}", 0.0, True
        if not retry or attempt == tries:
            break
        time.sleep(max(wait, backoff * 2 ** (attempt - 1)))
    return None, status, None, attempt, err


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--questions", default="eval/questions.jsonl")
    ap.add_argument("--api", default="http://localhost:8080/query")
    ap.add_argument("--out", default="results/baseline_raw.json")
    ap.add_argument("--collection", default=None, help="Qdrant collection (experiments)")
    ap.add_argument("--top-k", type=int, default=None)
    ap.add_argument("--every", type=int, default=1, help="use every N-th question (subset)")
    ap.add_argument("--ids", default="", help="comma separated question ids")
    ap.add_argument("--category", default="", help="comma separated words, e.g. simple,exclusion")
    ap.add_argument("--sleep", type=float, default=4.0, help="pause between questions (seconds)")
    ap.add_argument("--tries", type=int, default=5)
    ap.add_argument("--backoff", type=float, default=5.0)
    ap.add_argument("--resume", action="store_true", help="keep successful rows already in --out")
    a = ap.parse_args()

    qs = [json.loads(l) for l in open(a.questions, encoding="utf-8") if l.strip()]
    if a.ids:
        want = {int(x) for x in a.ids.split(",") if x.strip()}
        qs = [q for q in qs if q["id"] in want]
    if a.category:
        keys = [c.strip().lower() for c in a.category.split(",") if c.strip()]
        qs = [q for q in qs if any(k in q["category"].lower() for k in keys)]
    if a.every > 1:
        qs = qs[::a.every]

    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    done = {}
    if a.resume and os.path.exists(a.out):
        for r in json.load(open(a.out, encoding="utf-8")):
            if r.get("status") == 200:
                done[r["id"]] = r

    results = []
    with httpx.Client() as client:
        for n, q in enumerate(qs, 1):
            if q["id"] in done:
                results.append(done[q["id"]])
                continue
            payload = {"question": q["question"]}
            if a.collection:
                payload["collection"] = a.collection
            if a.top_k:
                payload["top_k"] = a.top_k
            data, status, lat, attempts, err = ask(client, a.api, payload, a.tries, a.backoff)
            data = data or {}
            rec = {**q,
                   "response": data.get("answer", ""),
                   "abstained": bool(data.get("abstained", False)),
                   "retrieved_contexts": data.get("contexts", []),
                   "pred_sources": data.get("sources", []),
                   "request_id": data.get("request_id"),
                   "latency_s": round(lat, 3) if lat is not None else None,
                   "attempts": attempts, "status": status, "error": err,
                   "config": {"collection": a.collection, "top_k": a.top_k}}
            results.append(rec)
            json.dump(results, open(a.out, "w", encoding="utf-8"), indent=1, ensure_ascii=False)
            state = "OK " if status == 200 else "ERR"
            print(f"[{n}/{len(qs)}] id={q['id']} {q['category']:<14} {state} "
                  f"{rec['latency_s']}s attempts={attempts} abstained={rec['abstained']} {err or ''}", flush=True)
            time.sleep(a.sleep)

    bad = sum(1 for r in results if r["status"] != 200)
    print(f"saved {len(results)} rows to {a.out}  (failed: {bad})")
    if bad:
        print("Failed rows: run again with --resume to retry only those.")


if __name__ == "__main__":
    main()
