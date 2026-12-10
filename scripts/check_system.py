#!/usr/bin/env python3
"""
scripts/check_system.py - run this FIRST on your laptop after `docker compose up`. It tells you if the system is healthy.

  python scripts/check_system.py
  python scripts/check_system.py --collection insurance_chunks --pdfs data/pdfs

Checks: gateway health, Qdrant collection + number of chunks per PDF (0 chunks = that PDF was not ingested),
a few sample questions (answer / abstained / sources / latency), and (optional) Prometheus + Grafana.
"""
import argparse, glob, os, sys
import httpx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8080")
    ap.add_argument("--qdrant", default="http://localhost:6333")
    ap.add_argument("--collection", default="insurance_chunks")
    ap.add_argument("--pdfs", default="data/pdfs")
    a = ap.parse_args()
    problems = 0

    def line(ok, msg):
        print(("[OK]   " if ok else "[FAIL] ") + msg)

    # 1. gateway
    try:
        r = httpx.get(a.api + "/health", timeout=5)
        line(r.status_code == 200, f"gateway {a.api}/health -> {r.status_code}")
        problems += r.status_code != 200
    except Exception as e:
        line(False, f"gateway not reachable: {e}")
        print("       Is Docker running?  docker compose ps")
        sys.exit(1)

    # 2. qdrant
    try:
        r = httpx.get(f"{a.qdrant}/collections/{a.collection}", timeout=10)
        if r.status_code != 200:
            line(False, f"collection '{a.collection}' not found. Load the PDFs (see guide, Phase 0).")
            problems += 1
        else:
            pts = r.json()["result"].get("points_count")
            line(bool(pts), f"collection '{a.collection}': {pts} chunks")
            problems += not pts
            for p in sorted(glob.glob(os.path.join(a.pdfs, "*.pdf"))):
                doc = os.path.basename(p)[:-4]
                if doc.lower().startswith("bad"):
                    continue
                body = {"filter": {"must": [{"key": "doc_id", "match": {"value": doc}}]}, "exact": True}
                c = httpx.post(f"{a.qdrant}/collections/{a.collection}/points/count", json=body, timeout=30)
                n = c.json()["result"]["count"] if c.status_code == 200 else "?"
                line(n not in (0, "?"), f"   {doc}: {n} chunks")
                problems += n in (0, "?")
    except Exception as e:
        line(False, f"qdrant check failed: {e}")
        problems += 1

    # 3. sample questions
    qs = ["What risks are covered under the motor insurance policy?",
          "What are the major exclusions under the home insurance policy?",
          "Does international travel insurance cover medical emergencies?",
          "What is the price of Bitcoin today?"]
    print("\nSample questions:")
    for q in qs:
        try:
            r = httpx.post(a.api + "/query", json={"question": q}, timeout=120)
            if r.status_code != 200:
                line(False, f"{q[:60]} -> HTTP {r.status_code} {r.text[:120]}")
                problems += 1
                continue
            d = r.json()
            src = ", ".join(f"{s['doc_id']}:p{s['page']}({s['score']})" for s in d.get("sources", [])[:3])
            line(True, f"{q[:60]}")
            print(f"       abstained={d.get('abstained')}  latency={d.get('latency_ms')}ms  top sources: {src}")
            print(f"       answer: {d.get('answer', '')[:160]!r}")
        except Exception as e:
            line(False, f"{q[:60]} -> {e}")
            problems += 1

    # 4. optional monitoring (A's step 5)
    print("\nMonitoring (optional, Member A's Step 5):")
    for name, url in [("Prometheus", "http://localhost:9090/-/ready"), ("Grafana", "http://localhost:3000/api/health")]:
        try:
            r = httpx.get(url, timeout=3)
            print(f"[OK]   {name} up ({r.status_code})")
        except Exception:
            print(f"[--]   {name} not up yet (this is fine until Step 5 is pushed)")

    print("\nRESULT:", "ALL GOOD" if not problems else f"{problems} problem(s) found")
    sys.exit(1 if problems else 0)


if __name__ == "__main__":
    main()
