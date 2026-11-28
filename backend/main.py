"""Chat backend. Runs in "fake" mode by default so no API key or cost is needed.

Set MODEL_MODE=real and provide LLM_API_KEY to call a model through OpenRouter. The default
model name, openrouter/free, routes to one of its free models. Free providers may log
prompts, so send test text only.

Metrics: every request is counted by method, route and status code, and timed. Prometheus
scrapes them from GET /metrics. That is what makes an HTTP error rate possible.
"""
import json
import os
import socket
import time
import urllib.error
import urllib.request

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse, Response
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from pydantic import BaseModel, Field

app = FastAPI(title="chat-backend")

MODEL_MODE = os.getenv("MODEL_MODE", "fake")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")  # comes from a Kubernetes Secret, never from Git
LLM_API_URL = os.getenv("LLM_API_URL", "https://openrouter.ai/api/v1/chat/completions")
MODEL_NAME = os.getenv("MODEL_NAME", "openrouter/free")
MODEL_TIMEOUT_SECONDS = float(os.getenv("MODEL_TIMEOUT_SECONDS", "30"))
SYSTEM_PROMPT = "You are a concise assistant. Answer in at most three sentences."

REQUESTS = Counter("http_requests_total", "HTTP requests", ["method", "path", "status"])
LATENCY = Histogram(
    "http_request_duration_seconds",
    "HTTP request latency in seconds",
    ["method", "path"],
    buckets=(0.005, 0.01, 0.05, 0.1, 0.5, 1, 2.5, 5, 10, 20, 30, 60),  # model calls can take many seconds
)


@app.middleware("http")
async def record_metrics(request: Request, call_next):
    start = time.perf_counter()
    status = 500
    try:
        response = await call_next(request)
        status = response.status_code
        return response
    finally:
        route = request.scope.get("route")
        path = route.path if route else "unmatched"  # route template, not the raw URL (keeps labels few)
        if path != "/metrics":
            REQUESTS.labels(request.method, path, str(status)).inc()
            LATENCY.labels(request.method, path).observe(time.perf_counter() - start)


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)


def call_real_model(question: str) -> tuple[str, str]:
    """Return (answer, name of the model that answered). Failures become HTTP errors."""
    if not LLM_API_KEY:
        raise HTTPException(503, "real mode is on but no API key is configured")
    body = {
        "model": MODEL_NAME,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": question},
        ],
        "max_tokens": 500,
    }
    request = urllib.request.Request(
        LLM_API_URL,
        data=json.dumps(body).encode(),
        headers={"Authorization": f"Bearer {LLM_API_KEY}", "Content-Type": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=MODEL_TIMEOUT_SECONDS) as response:
            data = json.load(response)
        answer = data["choices"][0]["message"]["content"]
    except urllib.error.HTTPError as err:
        if err.code == 429:
            raise HTTPException(429, "model provider rate limit reached")
        raise HTTPException(502, f"model provider returned HTTP {err.code}")
    except TimeoutError:
        raise HTTPException(504, "model provider timed out")
    except urllib.error.URLError:
        raise HTTPException(502, "could not reach the model provider")
    except (KeyError, IndexError, TypeError, ValueError):
        raise HTTPException(502, "unexpected reply from the model provider")
    if not answer:
        raise HTTPException(502, "model returned an empty answer")
    return answer, data.get("model", MODEL_NAME)


def generate_reply(question: str) -> tuple[str, str]:
    if MODEL_MODE == "real":
        return call_real_model(question)
    return f"[fake model] You asked: {question!r}", "fake"


@app.get("/health")
async def health():
    # Used by the Kubernetes probes. Async on purpose: it runs on the event loop, so it still
    # answers when every worker thread is busy waiting on a slow model call.
    return {"status": "ok"}


@app.get("/metrics")
async def metrics():
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.get("/fail")
def fail():
    # Always returns 500. Only for testing the error-rate metric.
    return JSONResponse({"error": "deliberate failure"}, status_code=500)


@app.post("/chat")
def chat(req: ChatRequest):
    answer, model = generate_reply(req.question)
    return {
        "answer": answer,
        "model": model,
        "mode": MODEL_MODE,
        "served_by": socket.gethostname(),  # the pod name, so we can see load spreading
    }
