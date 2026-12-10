#!/usr/bin/env python3
"""
eval/ragas_eval.py - Ragas scores (faithfulness, answer relevancy, context precision, context recall,
answer correctness) for ANSWERABLE questions, using a Groq judge model.

  export GROQ_API_KEY=...                      # Git Bash.   (use YOUR OWN key, not A's)
  python eval/ragas_eval.py --raw results/baseline_raw.json --limit 10      # small test first
  python eval/ragas_eval.py --raw results/baseline_raw.json --max-tokens 4096 --reasoning-effort low
  python eval/ragas_eval.py --raw results/baseline_raw.json                  # full run
  python eval/ragas_eval.py --raw results/baseline_raw.json --resume         # fill rows that failed (NaN)

Free-tier rate limits: rows are scored in small batches with a pause in between, few parallel workers,
and every finished batch is saved, so a crash or 429 never loses work. Re-run with --resume.
"""
import argparse, json, math, os, sys, time, warnings
warnings.filterwarnings("ignore")
import pandas as pd

from ragas import evaluate
from ragas.run_config import RunConfig
try:                                              # ragas >= 0.2
    from ragas import EvaluationDataset
    NEW = True
except ImportError:                               # older ragas
    from datasets import Dataset
    NEW = False
try:
    from ragas.metrics import faithfulness, answer_relevancy, context_precision, context_recall, answer_correctness
    METRICS = [faithfulness, answer_relevancy, context_precision, context_recall, answer_correctness]
except ImportError:
    from ragas.metrics import Faithfulness, ResponseRelevancy, LLMContextPrecisionWithReference, LLMContextRecall, AnswerCorrectness
    METRICS = [Faithfulness(), ResponseRelevancy(), LLMContextPrecisionWithReference(), LLMContextRecall(), AnswerCorrectness()]
for m in METRICS:                                 # Groq does not support n>1 completions
    if hasattr(m, "strictness"):
        m.strictness = 1

CANON = [("faith", "faithfulness"), ("relevan", "answer_relevancy"), ("precision", "context_precision"),
         ("recall", "context_recall"), ("correct", "answer_correctness")]


def canon_name(col):
    c = col.lower()
    for key, name in CANON:
        if key in c:
            return name
    return None


def make_dataset(rows):
    if NEW:
        return EvaluationDataset.from_list([{"user_input": r["question"], "response": r["response"],
                                             "retrieved_contexts": r["retrieved_contexts"], "reference": r["reference"]}
                                            for r in rows])
    return Dataset.from_list([{"question": r["question"], "answer": r["response"], "contexts": r["retrieved_contexts"],
                               "ground_truth": r["reference"]} for r in rows])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--raw", required=True)
    ap.add_argument("--out", default="")
    ap.add_argument("--judge", default="openai/gpt-oss-120b")
    ap.add_argument("--max-tokens", type=int, default=4096,
                    help="max tokens per judge answer. Too small => LLMDidNotFinishException")
    ap.add_argument("--reasoning-effort", default="low", choices=["low", "medium", "high", "none"],
                    help="gpt-oss reasoning models think before answering; low saves tokens. Use none for non-reasoning judges")
    ap.add_argument("--embed-model", default="BAAI/bge-small-en-v1.5")
    ap.add_argument("--batch", type=int, default=5, help="questions per batch")
    ap.add_argument("--pause", type=float, default=30, help="seconds between batches")
    ap.add_argument("--workers", type=int, default=2)
    ap.add_argument("--timeout", type=int, default=240)
    ap.add_argument("--limit", type=int, default=0, help="only the first N answerable rows (test run)")
    ap.add_argument("--resume", action="store_true")
    a = ap.parse_args()

    from langchain_groq import ChatGroq
    from langchain_huggingface import HuggingFaceEmbeddings
    from ragas.llms import LangchainLLMWrapper
    from ragas.embeddings import LangchainEmbeddingsWrapper
    if not os.getenv("GROQ_API_KEY"):
        sys.exit("GROQ_API_KEY is not set")

    out = a.out or a.raw.replace("_raw.json", "_ragas.csv")
    rows = json.load(open(a.raw, encoding="utf-8"))
    skipped = [r["id"] for r in rows if r.get("status") != 200]
    rows = [r for r in rows if r.get("status") == 200 and r.get("reference") and r["response"]]
    # abstained answerable questions are kept on purpose: they are real failures and should lower the scores
    if a.limit:
        rows = rows[:a.limit]
    print(f"{len(rows)} answerable rows to score; skipped failed requests: {skipped}")

    prev = pd.DataFrame()
    if a.resume and os.path.exists(out):
        prev = pd.read_csv(out)
        names = [c for _, c in CANON if c in prev.columns]
        complete = set(prev.loc[prev[names].notna().all(axis=1), "id"]) if names else set()
        rows_todo = [r for r in rows if r["id"] not in complete]
        prev = prev[prev["id"].isin(complete)]
        print(f"resume: {len(complete)} rows already complete, {len(rows_todo)} to do")
        rows = rows_todo

    kw = dict(model=a.judge, temperature=0, max_retries=6, max_tokens=a.max_tokens)
    if a.reasoning_effort != "none":
        kw["reasoning_effort"] = a.reasoning_effort
    try:
        chat = ChatGroq(**kw)
    except TypeError:                                  # older langchain-groq
        eff = kw.pop("reasoning_effort", None)
        chat = ChatGroq(**kw, model_kwargs={"reasoning_effort": eff} if eff else {})
    llm = LangchainLLMWrapper(chat)
    emb = LangchainEmbeddingsWrapper(HuggingFaceEmbeddings(model_name=a.embed_model))
    cfg = RunConfig(max_workers=a.workers, timeout=a.timeout, max_retries=8)

    parts = [prev] if len(prev) else []
    for i in range(0, len(rows), a.batch):
        chunk = rows[i:i + a.batch]
        print(f"--- batch {i // a.batch + 1}/{math.ceil(len(rows) / a.batch)} (ids {[r['id'] for r in chunk]})", flush=True)
        res = evaluate(make_dataset(chunk), metrics=METRICS, llm=llm, embeddings=emb,
                       run_config=cfg, raise_exceptions=False, show_progress=True)
        df = res.to_pandas()
        keep = {}
        for col in df.columns:
            n = canon_name(col)
            if n and n not in keep.values() and pd.api.types.is_numeric_dtype(df[col]):
                keep[col] = n
        df = df[list(keep)].rename(columns=keep)
        df.insert(0, "id", [r["id"] for r in chunk])
        df.insert(1, "category", [r["category"] for r in chunk])
        df["latency_s"] = [r["latency_s"] for r in chunk]
        df["abstained"] = [r["abstained"] for r in chunk]
        parts.append(df)
        pd.concat(parts, ignore_index=True).to_csv(out, index=False)
        if i + a.batch < len(rows):
            time.sleep(a.pause)

    full = pd.concat(parts, ignore_index=True) if parts else pd.DataFrame()
    if full.empty:
        sys.exit("nothing scored")
    full.to_csv(out, index=False)
    mcols = [c for _, c in CANON if c in full.columns]
    print("\n=== MEAN SCORES (overall) ===")
    print(full[mcols].mean().round(3).to_string())
    print("\n=== BY CATEGORY ===")
    print(full.groupby("category")[mcols].mean().round(3).to_string())
    nan_rows = full[full[mcols].isna().any(axis=1)]["id"].tolist()
    if nan_rows:
        print(f"\nWARNING: {len(nan_rows)} rows have missing scores (rate limit / timeout): ids {nan_rows}")
        print("Run the same command again with --resume to fill them.")
    print(f"\nsaved {out}")


if __name__ == "__main__":
    main()
