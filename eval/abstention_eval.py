#!/usr/bin/env python3
"""
eval/abstention_eval.py - metrics that need NO judge LLM (so no rate limit):
  * abstention: unanswerable / irrelevant questions should be refused; answerable ones should not
  * retrieval hit: did the retrieved sources contain the gold document / gold page?
  * latency: average, p50, p95

  python eval/abstention_eval.py --raw results/baseline_raw.json
Writes results/baseline_abstention.md next to the raw file.
"""
import argparse, json, os, statistics as st


def p95(v):
    v = sorted(v)
    return v[min(len(v) - 1, int(round(0.95 * (len(v) - 1))))] if v else float("nan")


def kind(q):
    c = q["category"].lower()
    if "irrelev" in c:
        return "irrelevant"
    if "unanswer" in c or not q.get("reference"):
        return "unanswerable"
    return "answerable"


def analyse(rows):
    ok = [r for r in rows if r.get("status") == 200]
    out = {"n_total": len(rows), "n_errors": len(rows) - len(ok)}
    ans = [r for r in ok if kind(r) == "answerable"]
    un = [r for r in ok if kind(r) == "unanswerable"]
    irr = [r for r in ok if kind(r) == "irrelevant"]
    out.update(answerable_n=len(ans), unans_n=len(un), irr_n=len(irr))
    out["false_abstain"] = sum(1 for r in ans if r["abstained"])
    out["unans_correct"] = sum(1 for r in un if r["abstained"])
    out["irr_correct"] = sum(1 for r in irr if r["abstained"])
    doc_hit = page_hit = with_gold = 0
    misses = []
    for r in ans:
        gold = [(s["doc_id"], s["page"]) for s in (r.get("sources") or [])]
        if not gold:
            continue
        with_gold += 1
        got = [(s["doc_id"], s["page"]) for s in r.get("pred_sources", [])]
        dh = any(g[0] == p[0] for g in gold for p in got)
        ph = any(g == p for g in gold for p in got)
        doc_hit += dh
        page_hit += ph
        if not ph:
            misses.append((r["id"], r["category"], r["question"], gold, got, dh))
    out.update(with_gold=with_gold, doc_hit=doc_hit, page_hit=page_hit, misses=misses)
    out["false_abstain_rows"] = [r for r in ans if r["abstained"]]
    out["wrong_answer_rows"] = [r for r in un + irr if not r["abstained"]]
    lat = [r["latency_s"] for r in ok if r.get("latency_s") is not None]
    out["lat_avg"] = st.mean(lat) if lat else float("nan")
    out["lat_p50"] = st.median(lat) if lat else float("nan")
    out["lat_p95"] = p95(lat)
    return out


def pct(a, b):
    return f"{a}/{b} = {a / b:.0%}" if b else "n/a"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    rows = json.load(open(a.raw, encoding="utf-8"))
    m = analyse(rows)
    out = a.out or a.raw.replace("_raw.json", "_abstention.md")
    L = [f"# Abstention + retrieval check: {os.path.basename(a.raw)}", "",
         f"Rows: {m['n_total']} (failed requests: {m['n_errors']}, excluded below)", "",
         "| Metric | Result |", "|---|---|",
         f"| Correct abstention, unanswerable | {pct(m['unans_correct'], m['unans_n'])} |",
         f"| Correct abstention, irrelevant | {pct(m['irr_correct'], m['irr_n'])} |",
         f"| False abstention on answerable questions (lower is better) | {pct(m['false_abstain'], m['answerable_n'])} |",
         f"| Retrieval: gold document found in sources | {pct(m['doc_hit'], m['with_gold'])} |",
         f"| Retrieval: gold page found in sources | {pct(m['page_hit'], m['with_gold'])} |",
         f"| Latency avg / p50 / p95 (s) | {m['lat_avg']:.2f} / {m['lat_p50']:.2f} / {m['lat_p95']:.2f} |", ""]
    if m["misses"]:
        L += ["## Retrieval misses (gold page not in retrieved sources)", "",
              "doc_ok=True means the right document was retrieved but another page; False means a WRONG document.", ""]
        for qid, cat, q, gold, got, dh in m["misses"]:
            L.append(f"- Q{qid} [{cat}] doc_ok={dh}: {q[:90]}  | gold: {gold}  | got: {got[:3]}")
        L.append("")
    if m["false_abstain_rows"]:
        L += ["## Answerable questions that were refused (false abstain)", ""]
        L += [f"- Q{r['id']}: {r['question'][:100]}" for r in m["false_abstain_rows"]] + [""]
    if m["wrong_answer_rows"]:
        L += ["## Unanswerable/irrelevant questions that got an answer (should have been refused)", ""]
        L += [f"- Q{r['id']} [{r['category']}]: {r['question'][:80]} -> {r['response'][:80]}" for r in m["wrong_answer_rows"]] + [""]
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    open(out, "w", encoding="utf-8").write("\n".join(L))
    print("\n".join(L))
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
