import json, logging, sys, time, uuid
from prometheus_client import Counter, Histogram, make_asgi_app

REQS = Counter("http_requests_total", "Requests", ["service", "endpoint", "status"])
LAT = Histogram("request_latency_seconds", "Request latency", ["service", "endpoint"],
                buckets=(.05, .1, .25, .5, 1, 2, 3, 5, 8, 12, 20, 30))
STAGE = Histogram("stage_latency_seconds", "Stage latency", ["stage"],
                  buckets=(.01, .025, .05, .1, .25, .5, 1, 2, 3, 5, 10))
TOKENS = Counter("llm_tokens_total", "LLM tokens", ["direction"])
COST = Counter("llm_cost_usd_total", "Estimated LLM cost USD")
RETR_SCORE = Histogram("retrieval_top_score", "Top retrieval score",
                       buckets=(.2, .3, .4, .5, .6, .7, .8, .9, 1.0))
ABSTAIN = Counter("abstentions_total", "Abstained answers")


class JsonFormatter(logging.Formatter):
    def __init__(self, service):
        super().__init__()
        self.service = service

    def format(self, r):
        d = {"ts": self.formatTime(r, "%Y-%m-%dT%H:%M:%S"), "service": self.service,
             "level": r.levelname, "msg": r.getMessage()}
        d.update(getattr(r, "extra_data", {}))
        return json.dumps(d, default=str)


def get_logger(service):
    lg = logging.getLogger(service)
    if not lg.handlers:
        h = logging.StreamHandler(sys.stdout)
        h.setFormatter(JsonFormatter(service))
        lg.addHandler(h)
        lg.setLevel(logging.INFO)
        lg.propagate = False
    return lg


def log(lg, msg, **kw):
    lg.info(msg, extra={"extra_data": kw})


def instrument(app, service):
    lg = get_logger(service)
    app.mount("/metrics", make_asgi_app())

    @app.middleware("http")
    async def mw(request, call_next):
        t = time.time()
        rid = request.headers.get("x-request-id") or str(uuid.uuid4())
        request.state.rid = rid
        path = request.url.path
        try:
            resp = await call_next(request)
            status = resp.status_code
        except Exception as e:
            REQS.labels(service, path, "500").inc()
            log(lg, "unhandled error", request_id=rid, error=str(e))
            raise
        dt = time.time() - t
        if not path.startswith("/metrics"):
            REQS.labels(service, path, str(status)).inc()
            LAT.labels(service, path).observe(dt)
            if path != "/health":
                log(lg, "request", request_id=rid, path=path, status=status, ms=round(dt * 1000, 1))
        resp.headers["x-request-id"] = rid
        return resp
