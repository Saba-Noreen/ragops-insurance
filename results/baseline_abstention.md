# Abstention + retrieval check: baseline_raw.json

Rows: 50 (failed requests: 0, excluded below)

| Metric | Result |
|---|---|
| Correct abstention, unanswerable | 4/5 = 80% |
| Correct abstention, irrelevant | 5/5 = 100% |
| False abstention on answerable questions (lower is better) | 10/40 = 25% |
| Retrieval: gold document found in sources | 39/40 = 98% |
| Retrieval: gold page found in sources | 37/40 = 92% |
| Latency avg / p50 / p95 (s) | 1.76 / 0.96 / 4.92 |

## Retrieval misses (gold page not in retrieved sources)

doc_ok=True means the right document was retrieved but another page; False means a WRONG document.

- Q14 [exclusions] doc_ok=False: Are a television, radio or air conditioner in my car covered?  | gold: [('ubl_motor', 3)]  | got: [('ubl_home', 11), ('ubl_travel_domestic', 6), ('ubl_travel_domestic', 10)]
- Q44 [cross_doc] doc_ok=True: How can the insurer or the insured cancel the motor policy and the domestic travel policy?  | gold: [('ubl_motor', 2), ('ubl_travel_domestic', 11)]  | got: [('ubl_travel_domestic', 7), ('ubl_travel_international', 5), ('ubl_travel_domestic', 10)]
- Q49 [cross_doc] doc_ok=True: Is earthquake damage covered under the motor, home and international travel policies?  | gold: [('ubl_motor', 1), ('ubl_home', 13), ('ubl_travel_international', 19)]  | got: [('ubl_travel_international', 5), ('ubl_travel_international', 12), ('ubl_travel_international', 18)]

## Answerable questions that were refused (false abstain)

- Q3: What is the maximum medical expense payable per accident under the motor policy?
- Q10: What must I do if my car is stolen?
- Q14: Are a television, radio or air conditioner in my car covered?
- Q15: Is theft by my own driver covered by motor insurance?
- Q23: What happens to my cover if I miss a premium installment?
- Q42: How do the motor and home policies treat flood damage?
- Q43: Is terrorism covered under the home, domestic travel and international travel policies?
- Q44: How can the insurer or the insured cancel the motor policy and the domestic travel policy?
- Q46: How do the domestic and international travel policies treat pre-existing medical conditions?
- Q49: Is earthquake damage covered under the motor, home and international travel policies?

## Unanswerable/irrelevant questions that got an answer (should have been refused)

- Q28 [unanswerable]: What documents are required to submit a motor insurance claim? -> The policy does not list any motor‑specific claim documents beyond the general r
