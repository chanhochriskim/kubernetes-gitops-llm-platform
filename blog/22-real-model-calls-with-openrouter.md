# Calling a real model from the cluster (OpenRouter)

## What OpenRouter is
One API in front of many AI models. You send a request to one address and name a model. Names ending in `:free` cost nothing. We use `openrouter/free`, a router that picks one of the free models for each request.

Limits on a free account, from its documentation at the time of writing (check the current ones): 20 requests per minute and 50 per day, and failed requests count. Some free providers log prompts and may train on them, so we send only test text.

## What changed
- `backend/main.py`: in real mode, `call_real_model()` sends the question with a short system prompt. It has a 30 second timeout and turns failures into clear HTTP errors: 429 (rate limit), 502 (provider error, bad or empty reply, unreachable), 504 (timeout), 503 (no key). The response now says which model answered.
- The latency histogram got larger buckets, because model calls take seconds.
- `deploy/app/backend.yaml`: image `chat-backend:0.3`, and `MODEL_NAME` and `MODEL_MODE` in the ConfigMap.

## Testing without a key
Before using the real service, we ran the code against a fake model server inside the container. All 8 cases behaved as intended: success, rate limit, provider error, timeout, malformed reply, empty answer, unreachable, and missing key. This tests our code, not the real provider.

## The key
The API key is a Kubernetes Secret named `llm-api-key`, created from a terminal. The command reads the key without showing it and pipes it into `kubectl`:

    read -rs "KEY?Paste key and press Enter: "; echo; printf %s "$KEY" | kubectl create secret generic llm-api-key --from-file=key=/dev/stdin; unset KEY

It is not in Git, and it disappears when the cluster is deleted, so it must be recreated after a rebuild. The Deployment marks it `optional: true`, so pods start without it.

## The ConfigMap lesson again
We rolled out the new code in fake mode, then changed only `MODEL_MODE` to `real` in Git.
- Argo CD updated the ConfigMap and showed `Synced`.
- The running pods still had `MODEL_MODE=fake` and still answered with the fake model.

Environment variables are read when a container starts. A restart (`kubectl rollout restart deployment/backend`) made new pods that read `real`. Argo CD stayed `Synced` after that manual restart. A GitOps-only alternative is to change something in the pod template in Git, which triggers a rollout by itself.

## What we saw (three requests)
| Question | Time | Model chosen by the router |
|---|---|---|
| What is a Kubernetes pod? | 1.9 s | liquid/lfm-3-1.7b:free |
| What does a CPU limit do to a Linux process? | 8.0 s | recursive/flint-v1.0:free |
| Reply with the single word: ready | 1.2 s | recursive/flint-v1.0:free |

- Latency varied from about 1 to 8 seconds.
- The router picked different models, so answers can differ from one call to the next.
- **A model answer was wrong.** The first one said a pod lets containers "run as a single process." They do not. The containers in a pod are separate processes that share a network and can share storage. A confident answer is not a correct one, which is why teams check model output with test questions (evals).

## Remember
- A secret lives in the cluster and is never committed.
- Updating a ConfigMap does not update environment variables in running pods.
- Treat model replies as unverified.
