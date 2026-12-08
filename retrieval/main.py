import os
from fastapi import FastAPI
from pydantic import BaseModel
from qdrant_client import QdrantClient
from common.obs import instrument

app = FastAPI(); instrument(app, "retrieval")
qc = QdrantClient(url=os.getenv("QDRANT_URL", "http://qdrant1:6333"), timeout=10)
DEFAULT_COL = os.getenv("COLLECTION", "insurance_chunks")

class Req(BaseModel):
    vector: list[float]
    top_k: int = 5
    collection: str | None = None

@app.get("/health")
def health():
    qc.get_collections()
    return {"status": "ok"}

@app.post("/search")
def search(r: Req):
    hits = qc.query_points(r.collection or DEFAULT_COL, query=r.vector, limit=r.top_k, with_payload=True).points
    return {"results": [{"score": h.score, **h.payload} for h in hits]}
