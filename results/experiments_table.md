| config | collection | top_k | avg_latency_s | p95_latency_s | doc_hit | page_hit | false_abstain | correct_abstain | faithfulness | answer_relevancy | context_precision | context_recall | answer_correctness | scored_rows |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | default | default | 1.64 | 4.36 | 19/20 | 19/20 | 4/20 | 1/1 |  |  |  |  |  |  |
| c256 | c256_o10 | 5 | 0.99 | 2.35 | 12/12 | 12/12 | 0/12 | 1/1 |  |  |  |  |  |  |
| dryrun | default | default | 0.89 | 1.14 | 7/7 | 7/7 | 1/7 | 3/3 | 0.88 | 0.906 | 0.7 | 0.7 | 0.767 | 5 |