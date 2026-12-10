#!/usr/bin/env python3
"""
faulttests/probe.py - keeps sending questions while you break something in another terminal.
It prints one line per request and saves a CSV (evidence for the report), then a summary:
when the first error happened, how long the outage was, how many requests failed.

  Terminal 1:  python faulttests/probe.py --label t1_embedding_down --seconds 90
  Terminal 2:  (inject the fault, e.g. docker stop <container>, wait ~30s, then docker start <container>)
"""
import argparse, csv, os, statistics as st, time
import httpx


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--api", default="http://localhost:8080/query")
    ap.add_argument("--question", default="What risks are covered under the motor insurance policy?")
    ap.add_argument("--seconds", type=int, default=90)
    ap.add_argument("--interval", type=float, default=1.0)
    ap.add_argument("--label", default="probe")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    out = a.out or f"results/fault/{a.label}.csv"
    os.makedirs(os.path.dirname(out), exist_ok=True)
    rows, t_start = [], time.time()
    with httpx.Client() as c, open(out, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["t_sec", "status", "latency_s", "abstained", "note"])
        while time.time() - t_start < a.seconds:
            t0 = time.time()
            status, abst, note = "ERR", "", ""
            try:
                r = c.post(a.api, json={"question": a.question}, timeout=60)
                status = r.status_code
                if status == 200:
                    abst = r.json().get("abstained")
                else:
                    note = r.text[:100].replace("\n", " ")
            except Exception as e:
                note = type(e).__name__
            lat = round(time.time() - t0, 3)
            t_rel = round(t0 - t_start, 1)
            rows.append((t_rel, status, lat))
            w.writerow([t_rel, status, lat, abst, note])
            f.flush()
            print(f"+{t_rel:6.1f}s  status={status}  {lat:6.3f}s  abstained={abst} {note}", flush=True)
            time.sleep(max(0, a.interval - (time.time() - t0)))
    ok = [r for r in rows if r[1] == 200]
    bad = [r for r in rows if r[1] != 200]
    print("\n===== SUMMARY =====")
    print(f"requests: {len(rows)}  ok: {len(ok)}  failed: {len(bad)}  success rate: {len(ok) / len(rows):.0%}")
    codes = {}
    for r in bad:
        codes[r[1]] = codes.get(r[1], 0) + 1
    print("failure codes:", codes or "none")
    if ok:
        lats = sorted(r[2] for r in ok)
        print(f"latency ok: avg {st.mean(lats):.2f}s  p95 {lats[min(len(lats) - 1, int(0.95 * (len(lats) - 1)))]:.2f}s")
    if bad:
        first, last = bad[0][0], bad[-1][0]
        print(f"first failure at +{first}s, last failure at +{last}s (outage window about {last - first:.1f}s)")
    print(f"saved {out}")


if __name__ == "__main__":
    main()
