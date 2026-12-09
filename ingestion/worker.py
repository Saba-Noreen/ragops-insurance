import os, json, uuid, hashlib, time, traceback
import fitz, redis, httpx
from qdrant_client import QdrantClient
from qdrant_client.models import VectorParams, Distance, PointStruct, Filter, FieldCondition, MatchValue
from prometheus_client import Counter, Histogram, start_http_server
from common.obs import get_logger, log

SVC = "ingestion"
lg = get_logger(SVC)
QDRANT = os.getenv("QDRANT_URL", "http://qdrant1:6333")
EMB = os.getenv("EMBEDDING_URL", "http://embedding:8000")
RED = os.getenv("REDIS_URL", "redis://redis:6379/0")
DEFAULT_COL = os.getenv("COLLECTION", "insurance_chunks")
TITLES = {
    "ubl_home": "Home and property insurance policy wordings (fire, burglary, earthquake, flood, riot endorsements)",
    "ubl_motor": "Motor private car insurance policy wordings",
    "ubl_travel_domestic": "Domestic air travel insurance policy wordings",
    "ubl_travel_international": "International travel insurance policy wordings",
}
qc = QdrantClient(url=QDRANT, timeout=30)
r = redis.from_url(RED, socket_timeout=30, socket_connect_timeout=10, health_check_interval=15)

CHUNKS = Counter("chunks_indexed_total", "Chunks indexed")
DOCS_OK = Counter("docs_indexed_total", "Docs indexed")
DOCS_FAIL = Counter("docs_failed_total", "Docs failed")
DOCS_DUP = Counter("docs_duplicate_total", "Duplicate docs skipped")
ING_LAT = Histogram("ingest_doc_seconds", "Seconds per document")


def ensure_collection(col):
    try:
        if not qc.collection_exists(col):
            qc.create_collection(col, vectors_config=VectorParams(size=384, distance=Distance.COSINE),
                                 shard_number=2, replication_factor=2)
    except Exception as e:  # another worker may have created it first
        log(lg, "collection create race/ignored", error=str(e))


def chunk_words(text, size, overlap):
    w = text.split()
    step = max(1, int(size * (1 - overlap)))
    out = []
    for i in range(0, len(w), step):
        piece = w[i:i + size]
        if len(piece) > 20:
            out.append(" ".join(piece))
        if i + size >= len(w):
            break
    return out


def guess_section(page_text):
    for line in page_text.splitlines()[:6]:
        s = line.strip()
        if 3 < len(s) < 80 and (s.isupper() or s.lower().startswith("section")):
            return s
    return ""


def embed(texts):
    vecs = []
    for i in range(0, len(texts), 32):
        for attempt in range(3):  # bounded retries
            try:
                resp = httpx.post(EMB + "/embed", json={"texts": texts[i:i + 32], "is_query": False}, timeout=60)
                resp.raise_for_status()
                vecs += resp.json()["vectors"]
                break
            except Exception:
                if attempt == 2:
                    raise
                time.sleep(2 ** attempt)
    return vecs


def already_indexed(col, fhash):
    res, _ = qc.scroll(col, scroll_filter=Filter(must=[FieldCondition(key="file_hash", match=MatchValue(value=fhash))]),
                       limit=1)
    return len(res) > 0


def process(job):
    path = job["path"]
    col = job.get("collection", DEFAULT_COL)
    size = int(job.get("chunk_words", 380))
    ov = float(job.get("overlap", 0.10))
    t0 = time.time()
    ensure_collection(col)
    raw = open(path, "rb").read()
    fhash = hashlib.sha256(raw).hexdigest()
    doc_id = os.path.basename(path).rsplit(".", 1)[0]
    if already_indexed(col, fhash):
        DOCS_DUP.inc()
        log(lg, "duplicate skipped", doc_id=doc_id, collection=col)
        return
    pdf = fitz.open(stream=raw, filetype="pdf")  # invalid PDF raises here
    texts, payloads = [], []
    for pno, page in enumerate(pdf, start=1):
        raw_txt = page.get_text()
        ptxt = " ".join(raw_txt.split())
        sec = guess_section(raw_txt)
        for ci, ch in enumerate(chunk_words(ptxt, size, ov)):
            texts.append(TITLES.get(doc_id, doc_id) + ". " + ch)
            payloads.append({"doc_id": doc_id, "page": pno, "section": sec, "text": ch,
                             "file_hash": fhash, "chunk_idx": ci})
    if not texts:
        raise ValueError("no extractable text")
    vecs = embed(texts)
    points = [PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, f"{fhash}-{p['page']}-{p['chunk_idx']}")),
                          vector=v, payload=p) for v, p in zip(vecs, payloads)]
    for i in range(0, len(points), 128):
        qc.upsert(col, points=points[i:i + 128], wait=True)
    CHUNKS.inc(len(points))
    DOCS_OK.inc()
    ING_LAT.observe(time.time() - t0)
    log(lg, "indexed", doc_id=doc_id, chunks=len(points), collection=col, seconds=round(time.time() - t0, 2))


if __name__ == "__main__":
    start_http_server(8000)  # /metrics
    log(lg, "worker started")
    while True:
        try:
            item = r.blpop("ingest_queue", timeout=5)
        except (redis.exceptions.TimeoutError, redis.exceptions.ConnectionError) as e:
            log(lg, "redis unavailable, retrying", error=str(e))
            time.sleep(2)
            continue
        if not item:
            continue
        job = json.loads(item[1])
        try:
            process(job)
        except Exception as e:
            DOCS_FAIL.inc()
            r.rpush("ingest_failed", json.dumps({"job": job, "error": str(e)}))
            log(lg, "ingestion failed", path=job.get("path"), error=str(e), trace=traceback.format_exc()[-300:])
