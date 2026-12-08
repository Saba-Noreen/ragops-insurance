import os, time, httpx
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from common.obs import instrument, STAGE, RETR_SCORE, ABSTAIN, get_logger, log

app = FastAPI(); instrument(app, "gateway"); lg = get_logger("gateway")
EMB = os.getenv("EMBEDDING_URL", "http://embedding:8000")
RET = os.getenv("RETRIEVAL_URL", "http://retrieval:8000")
GEN = os.getenv("GENERATION_URL", "http://generation:8000")
THRESH = float(os.getenv("SCORE_THRESHOLD", "0.50"))
TOP_K = int(os.getenv("TOP_K", "5"))
MAX_INFLIGHT = int(os.getenv("MAX_INFLIGHT", "60"))
inflight = 0
ABSTAIN_MSG = "Mere paas available policy documents mein is sawal ka jawab nahi hai."

class Query(BaseModel):
    question: str
    top_k: int | None = None
    collection: str | None = None

@app.get("/health")
def health():
    return {"status": "ok"}

async def call(c, stage, url, payload, rid):
    t = time.time()
    try:
        r = await c.post(url, json=payload, headers={"x-request-id": rid})
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as e:
        log(lg, "downstream error", request_id=rid, stage=stage, error=str(e))
        raise HTTPException(503, f"{stage} service unavailable")
    finally:
        STAGE.labels(stage).observe(time.time() - t)

@app.post("/query")
async def query(q: Query, request: Request):
    global inflight
    rid = request.state.rid
    t0 = time.time()
    if inflight >= MAX_INFLIGHT:
        return JSONResponse({"error": "busy, retry later", "request_id": rid}, status_code=429)
    inflight += 1
    try:
        async with httpx.AsyncClient(timeout=30) as c:
            e = await call(c, "embedding", EMB + "/embed", {"texts": [q.question], "is_query": True}, rid)
            s = await call(c, "retrieval", RET + "/search",
                           {"vector": e["vectors"][0], "top_k": q.top_k or TOP_K, "collection": q.collection}, rid)
            res = s["results"]
            top = res[0]["score"] if res else 0.0
            RETR_SCORE.observe(top)
            ids = [f"{x['doc_id']}:p{x['page']}" for x in res]
            log(lg, "retrieval", request_id=rid, top_score=round(top, 3), retrieved=ids)
            base = {"request_id": rid,
                    "sources": [{"doc_id": x["doc_id"], "page": x["page"], "score": round(x["score"], 3)} for x in res],
                    "contexts": [x["text"] for x in res]}
            if not res or top < THRESH:
                ABSTAIN.inc()
                base.update(answer=ABSTAIN_MSG, abstained=True)
                base["latency_ms"] = round((time.time() - t0) * 1000)
                return base
            g = await call(c, "generation", GEN + "/generate", {"question": q.question, "contexts": res}, rid)
            ans = g["answer"]
            abst = "INSUFFICIENT_CONTEXT" in ans
            if abst:
                ABSTAIN.inc()
                ans = ABSTAIN_MSG
            base.update(answer=ans, abstained=abst)
            base["latency_ms"] = round((time.time() - t0) * 1000)
            return base
    finally:
        inflight -= 1