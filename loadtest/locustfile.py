"""
loadtest/locustfile.py - the questions are taken from eval/questions.jsonl (85% answerable, 15% unanswerable/irrelevant).
Run by hand:  python -m locust -f loadtest/locustfile.py --headless -u 10 -r 5 -t 60s --host http://localhost:8080
Or use loadtest/run_matrix.sh for the whole matrix.
"""
import json, os, random
from locust import HttpUser, task, between

FALLBACK = ["What risks are covered under the motor insurance policy?",
            "What are the major exclusions under the home insurance policy?",
            "Does international travel insurance cover medical emergencies?",
            "What documents are required to submit a motor insurance claim?"]
ANSWERABLE, OTHER = [], []
path = os.getenv("QUESTIONS", "eval/questions.jsonl")
if os.path.exists(path):
    for line in open(path, encoding="utf-8"):
        if not line.strip():
            continue
        q = json.loads(line)
        cat = q["category"].lower()
        (OTHER if ("unanswer" in cat or "irrelev" in cat) else ANSWERABLE).append(q["question"])
ANSWERABLE = ANSWERABLE or FALLBACK


class RagUser(HttpUser):
    wait_time = between(0.5, 1.5)

    @task
    def ask(self):
        pool = OTHER if (OTHER and random.random() < 0.15) else ANSWERABLE
        with self.client.post("/query", json={"question": random.choice(pool)}, name="/query", catch_response=True) as r:
            if r.status_code != 200:
                r.failure(f"HTTP {r.status_code}")
            else:
                r.success()
