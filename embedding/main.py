from fastapi import FastAPI
from pydantic import BaseModel
from sentence_transformers import SentenceTransformer
from common.obs import instrument

app = FastAPI()
instrument(app, "embedding")
model = SentenceTransformer("BAAI/bge-small-en-v1.5")
PREFIX = "Represent this sentence for searching relevant passages: "


class Req(BaseModel):
    texts: list[str]
    is_query: bool = False


@app.get("/health")
def health():
    return {"status": "ok"}


@app.post("/embed")
def embed(r: Req):
    texts = [PREFIX + t for t in r.texts] if r.is_query else r.texts
    return {"vectors": model.encode(texts, normalize_embeddings=True, batch_size=32).tolist()}
