# Abstention + retrieval check: dryrun_raw.json

Rows: 10 (failed requests: 0, excluded below)

| Metric | Result |
|---|---|
| Correct abstention, unanswerable | 2/2 = 100% |
| Correct abstention, irrelevant | 1/1 = 100% |
| False abstention on answerable questions (lower is better) | 1/7 = 14% |
| Retrieval: gold document found in sources | 7/7 = 100% |
| Retrieval: gold page found in sources | 7/7 = 100% |
| Latency avg / p50 / p95 (s) | 0.89 / 1.00 / 1.14 |

## Answerable questions that were refused (false abstain)

- Q46: How do the domestic and international travel policies treat pre-existing medical conditions?
