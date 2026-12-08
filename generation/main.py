import os, asyncio, httpx
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel
from common.obs import instrument, TOKENS, COST, get_logger, log

app = FastAPI(); instrument(app, "generation"); lg = get_logger("generation")
URL = os.getenv("LLM_URL", "https://api.groq.com/openai/v1/chat/completions")
KEY = os.getenv("GROQ_API_KEY", "")
MODEL = os.getenv("LLM_MODEL", "llama-3.1-8b-instant")
SYSTEM = ("You are an insurance policy assistant. Answer ONLY using the provided context. "
          "Cite sources inline like [doc_id p.page]. If the context does not contain the answer, "
          "reply with exactly: INSUFFICIENT_CONTEXT")
PRICE_IN, PRICE_OUT = 0.05 / 1e6, 0.08 / 1e6

class Req(BaseModel):
    question: str
    contexts: list[dict]

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/generate")
async def generate(r: Req):
    ctx = "\n\n".join(f"[{c['doc_id']} p.{c['page']}] {c['text']}" for c in r.contexts)
    body = {"model": MODEL, "temperature": 0, "max_tokens": 1200, "reasoning_effort": "low",
            "messages": [{"role": "system", "content": SYSTEM},
                         {"role": "user", "content": f"Context:\n{ctx}\n\nQuestion: {r.question}"}]}
    for attempt in range(3):  # bounded retries
        try:
            async with httpx.AsyncClient(timeout=30) as c:
                resp = await c.post(URL, json=body, headers={"Authorization": f"Bearer {KEY}"})
            if resp.status_code == 429 or resp.status_code >= 500:
                raise httpx.HTTPError(f"retryable status {resp.status_code}")
            resp.raise_for_status()
            break
        except httpx.HTTPError as e:
            log(lg, "llm call failed", attempt=attempt, error=str(e))
            await asyncio.sleep(2 ** attempt)
    else:
        raise HTTPException(503, "LLM unavailable")
    d = resp.json(); u = d.get("usage", {})
    pi, po = u.get("prompt_tokens", 0), u.get("completion_tokens", 0)
    TOKENS.labels("input").inc(pi); TOKENS.labels("output").inc(po)
    COST.inc(pi * PRICE_IN + po * PRICE_OUT)
    return {"answer": d["choices"][0]["message"]["content"], "usage": u}
