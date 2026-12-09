import json, re, sys
qs = [json.loads(l) for l in open("eval/questions.jsonl", encoding="utf-8")]
start, end = int(sys.argv[1]), int(sys.argv[2])
for q in qs:
    if not (start <= q["id"] <= end): continue
    print("=" * 80)
    print(q["id"], q["category"], "|", q["question"])
    print("REF:", q["reference"])
    for s in q["sources"]:
        t = open(f"data/pdfs/{s['doc_id']}.txt", encoding="utf-8").read()
        m = re.search(rf"=== PAGE {s['page']} ===(.*?)(?==== PAGE|\Z)", t, re.S)
        print(f"\n--- {s['doc_id']} p{s['page']} ---")
        print((m.group(1) if m else "PAGE NOT FOUND").strip()[:6000])
