#!/usr/bin/env python3
"""
eval/summarize.py - one comparison table from all experiment results.

  python eval/summarize.py                         # looks at results/*_raw.json and results/*_ragas.csv
  python eval/summarize.py --names baseline,c256,c1024,o0,o20,k3,k10

Writes results/experiments_table.md and results/experiments_table.csv (paste the table into the report).
"""
import argparse, glob, json, os, sys
import pandas as pd
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from abstention_eval import analyse

COLS = ["faithfulness", "answer_relevancy", "context_precision", "context_recall", "answer_correctness"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default="results")
    ap.add_argument("--names", default="")
    ap.add_argument("--out", default="results/experiments_table")
    a = ap.parse_args()
    names = [n for n in a.names.split(",") if n] or sorted(
        os.path.basename(p)[:-len("_raw.json")] for p in glob.glob(os.path.join(a.dir, "*_raw.json")))
    rows = []
    for n in names:
        raw_p, rag_p = os.path.join(a.dir, f"{n}_raw.json"), os.path.join(a.dir, f"{n}_ragas.csv")
        if not os.path.exists(raw_p):
            print("skip (no raw file):", n); continue
        raw = json.load(open(raw_p, encoding="utf-8"))
        m = analyse(raw)
        cfg = next((r.get("config") for r in raw if r.get("config")), {}) or {}
        row = {"config": n, "collection": cfg.get("collection") or "default", "top_k": cfg.get("top_k") or "default"}
        if os.path.exists(rag_p):
            df = pd.read_csv(rag_p)
            for c in COLS:
                row[c] = round(df[c].mean(), 3) if c in df.columns else None
            row["scored_rows"] = len(df)
        row.update(avg_latency_s=round(m["lat_avg"], 2), p95_latency_s=round(m["lat_p95"], 2),
                   doc_hit=f"{m['doc_hit']}/{m['with_gold']}", page_hit=f"{m['page_hit']}/{m['with_gold']}",
                   false_abstain=f"{m['false_abstain']}/{m['answerable_n']}",
                   correct_abstain=f"{m['unans_correct'] + m['irr_correct']}/{m['unans_n'] + m['irr_n']}")
        rows.append(row)
    if not rows:
        sys.exit("no results found")
    df = pd.DataFrame(rows).convert_dtypes()
    os.makedirs(os.path.dirname(a.out) or ".", exist_ok=True)
    df.to_csv(a.out + ".csv", index=False)
    cols = list(df.columns)
    md = ["| " + " | ".join(cols) + " |", "|" + "---|" * len(cols)]
    for _, r in df.iterrows():
        md.append("| " + " | ".join("" if pd.isna(v) else str(v) for v in r) + " |")
    open(a.out + ".md", "w", encoding="utf-8").write("\n".join(md))
    print("\n".join(md))
    print(f"\nsaved {a.out}.md and {a.out}.csv")


if __name__ == "__main__":
    main()
