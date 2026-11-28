# A slow model, a health check, and a cascading failure

## The question
A model call can take seconds, while the pod mostly waits. What happens when many requests arrive at once? Does the CPU-based autoscaler help?

## The setup
To avoid using real API quota, we ran a stub "model" that waits 5 seconds and replies, and a separate copy of the backend that calls it (`manifests/phase3/slow-model/`). The copy had the same CPU and memory settings, probes and autoscaler as the real backend, and was never given the real key.

## Part 1: a burst of requests at once
| At once | Median wait | Slowest |
|---|---|---|
| 1 to 40 | 5.0 to 5.1 s | 5.5 s |
| 80 | 5.1 s | 10.0 s |
| 120 | 5.2 s | 10.2 s |
| 160 | 10.0 s | 15.1 s |

Each pod can work on 40 requests at a time, because normal (non-async) FastAPI routes run on a pool of 40 worker threads (checked inside the pod). A thread stays busy while it waits for the model. Two pods give about 80 places. Beyond that, requests wait in line, and the wait grows in 5 second steps. Some requests already waited at 80, probably because the Service spreads requests randomly and one pod received more than 40.

CPU peaked at 22% (target 50%), and the autoscaler stayed at 2 pods. Waiting uses almost no CPU, so a CPU-based autoscaler cannot see the queue.

## Part 2: 160 requests nonstop for 90 seconds
- Both pods were "not ready" at the same moment, more than once.
- One pod restarted for a failed liveness probe. The other restarted too, twice by the end.
- 1,366 of 1,486 requests succeeded. 120 were refused (about 8%).
- CPU spiked to 104% around the time of the restarts, and the autoscaler added a third pod. We think restarting pods caused the spike, but we did not prove it.

### Why: a cascading failure
1. All 40 threads were busy waiting for the model.
2. `/health` was a normal function, so it needed a thread too. It waited in the same line and timed out.
3. Kubernetes read that as "broken": readiness removed the pod, and liveness restarted it.
4. The other pod took all the traffic and was even more likely to fail.

Nothing was broken. The pods were busy. The health check turned "slow" into "down".

Pods do not take turns restarting. Each pod's probe is judged on its own. The "one at a time" behavior belongs to rolling updates.

## The fix
`def health()` became `async def health()`, and the same for `metrics()`. An async route runs on the server's event loop, so it answers even when all worker threads are busy. The chat route stayed as it was.

## Part 3: the same load after the fix (image 0.4)
| | Before | After |
|---|---|---|
| Restarts | 3 across the two original pods | 0 |
| Requests failed | 120 of 1,486 | 0 of 1,520 |
| Probe failures during load | yes | none (only the usual ones at startup) |
| Wait for successful requests | not recorded in this run | median 10.1 s, slowest 15.3 s |
| Pods | 2, then 3 | stayed at 2 |

The fix removed the failures. It did not add capacity, so requests still wait in line. CPU rose to about 55% near the end, and the autoscaler had not added a pod. We believe that is within its default 10% tolerance around the target, and the run ended before we could see more.

Each case was run once, so treat the numbers as examples.

## What would make waiting shorter (not done here)
- Make the model call itself async, so waiting does not hold a thread.
- Raise the number of threads.
- Autoscale on a better signal than CPU, such as requests in progress or latency.

## Remember
- A health check must not depend on the thing that gets busy.
- A liveness probe that is too eager can turn overload into an outage.
- CPU is the wrong autoscaling signal for work that mostly waits.

## Shipped
The fix was then applied to the real backend through Git (`deploy/app/backend.yaml`, image `chat-backend:0.4`), and the mode was set back to `fake` so that a rebuild works without an API key. Switching to a real model is a one-line change to `MODEL_MODE`, after creating the Secret again.
