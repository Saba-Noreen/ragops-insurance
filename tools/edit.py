import json, sys
qid, field, value = int(sys.argv[1]), sys.argv[2], sys.argv[3]
qs = [json.loads(l) for l in open("eval/questions.jsonl", encoding="utf-8")]
for q in qs:
    if q["id"] == qid:
        q[field] = json.loads(value)
        print("updated", qid, field)
with open("eval/questions.jsonl", "w", encoding="utf-8") as f:
    for q in qs:
        f.write(json.dumps(q, ensure_ascii=False) + "\n")
