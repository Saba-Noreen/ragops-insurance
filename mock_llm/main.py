import asyncio, random
from fastapi import FastAPI

app = FastAPI()

@app.get("/health")
def health():
    return {"status": "ok"}

@app.post("/v1/chat/completions")
async def chat():
    await asyncio.sleep(random.uniform(0.4, 0.8))
    return {"choices": [{"message": {"content": "Mock answer based on policy context [mock p.1]"}}],
            "usage": {"prompt_tokens": 800, "completion_tokens": 60}}
