#!/usr/bin/env python3
"""
loadtest/plot.py - turns results/load/*_stats.csv (+ *_docker.csv) into summary tables and graphs.
  python loadtest/plot.py
Creates results/load/summary_<mode>.csv/.md and PNG graphs: throughput, p95, avg latency, error rate, CPU, memory.
"""
import argparse, glob, os, re
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

UNIT = {"b": 1 / 1048576, "kib": 1 / 1024, "kb": 1 / 1024, "mib": 1, "mb": 1, "gib": 1024, "gb": 1024}


def to_mib(s):
    m = re.match(r"\s*([\d.]+)\s*([A-Za-z]+)", s or "")
    return float(m.group(1)) * UNIT.get(m.group(2).lower(), 1) if m else 0.0


def docker_summary(path):
    if not os.path.exists(path):
        return {}
    d = pd.read_csv(path, header=None, names=["ts", "name", "cpu", "mem"], on_bad_lines="skip")
    if d.empty:
        return {}
    d["cpu"] = d["cpu"].astype(str).str.rstrip("%").astype(float)
    d["mem"] = d["mem"].astype(str).str.split("/").str[0].map(to_mib)
    per_sample = d.groupby("ts")[["cpu", "mem"]].sum()
    top = d.groupby("name")["cpu"].mean().sort_values(ascending=False)
    return {"cpu_total_pct": round(per_sample["cpu"].mean(), 1), "mem_total_mib": round(per_sample["mem"].mean()),
            "top_cpu_container": top.index[0] if len(top) else "", "top_cpu_pct": round(top.iloc[0], 1) if len(top) else 0}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="results/load")
    a = ap.parse_args()
    rows = []
    for f in glob.glob(os.path.join(a.dir, "*_stats.csv")):
        m = re.match(r"(.+)_r(\d+)_u(\d+)_stats\.csv", os.path.basename(f))
        if not m:
            continue
        mode, R, U = m.group(1), int(m.group(2)), int(m.group(3))
        s = pd.read_csv(f)
        s = s[s["Name"] == "Aggregated"]
        if s.empty:
            continue
        s = s.iloc[0]
        n, fail = s["Request Count"], s["Failure Count"]
        row = {"mode": mode, "replicas": R, "users": U, "requests": int(n), "rps": round(s["Requests/s"], 2),
               "avg_ms": round(s["Average Response Time"]), "p50_ms": round(s["50%"]), "p95_ms": round(s["95%"]),
               "p99_ms": round(s["99%"]), "error_pct": round(100 * fail / max(1, n), 1)}
        row.update(docker_summary(f.replace("_stats.csv", "_docker.csv")))
        rows.append(row)
    if not rows:
        raise SystemExit(f"no *_stats.csv files in {a.dir}")
    df = pd.DataFrame(rows).sort_values(["mode", "replicas", "users"])
    for mode, g in df.groupby("mode"):
        g.to_csv(os.path.join(a.dir, f"summary_{mode}.csv"), index=False)
        cols = list(g.columns)
        md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
        for _, r in g.iterrows():
            md.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |")
        open(os.path.join(a.dir, f"summary_{mode}.md"), "w", encoding="utf-8").write("\n".join(md))
        for col, title in [("rps", "Throughput (requests/s)"), ("p95_ms", "P95 latency (ms)"), ("avg_ms", "Average latency (ms)"),
                           ("error_pct", "Error rate (%)"), ("cpu_total_pct", "Total CPU (% of one core)"),
                           ("mem_total_mib", "Total memory (MiB)")]:
            if col not in g.columns or g[col].isna().all():
                continue
            plt.figure(figsize=(6, 4))
            for R, gr in g.groupby("replicas"):
                plt.plot(gr["users"], gr[col], marker="o", label=f"{R} replica(s)")
            plt.xlabel("Concurrent users")
            plt.ylabel(title)
            plt.title(f"{title} - {mode} LLM")
            plt.grid(alpha=.3)
            plt.legend()
            plt.savefig(os.path.join(a.dir, f"{mode}_{col}.png"), dpi=150, bbox_inches="tight")
            plt.close()
        print(f"\n=== {mode} ===")
        print(g.to_string(index=False))
    print(f"\nsaved summaries and graphs in {a.dir}/")


if __name__ == "__main__":
    main()
