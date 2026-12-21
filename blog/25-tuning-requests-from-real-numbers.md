# Phase 4: Tuning requests and limits from real numbers

## The question
The backend had a CPU request of 50m, a CPU limit of 250m, a memory request of 64Mi and a memory limit of 128Mi. Were those good numbers, or guesses?

At idle the backend used about 3m of CPU and about 50Mi of memory. Idle is the wrong place to size anything, so we sent real `POST /chat` requests for about two minutes (fake model mode, `manifests/phase3/loadgen-chat.yaml`).

## What we measured (one run)
| | Setting | Under load |
|---|---|---|
| Memory peak | limit 128Mi | 72 Mi at most (from `memory.peak`, which includes file cache) |
| CPU used | request 50m, limit 250m | about 130m per pod |
| Throttling | | about 0.1 periods per second, so almost none |

## Rules we used
- **Memory limit: base it on the peak, not the average.** The kernel kills the container the first time it touches the limit. The average never matters to it. The `mem-leak` test showed this: the graph said about 27 MiB, and the container still died at 64.
- **Memory request: typical use.** The scheduler uses it to place the pod.
- **CPU limit: can be tighter.** Going over only means throttling, not death.
- **CPU request: close to real busy use.** It is also the base of the autoscaler's percentage.

## What we changed
Only one number: the backend CPU request, **50m to 100m**, through Git. Argo CD rolled it out in under 20 seconds. The memory numbers and both limits stayed. The memory limit leaves about 56 Mi of room above the measured peak.

## A request is more than a reservation
The autoscaler's percentage is usage divided by the **request**. Same usage, different request:
- 130m used, 50m request: 260%.
- 130m used, 100m request: 130%.

So the request also decides when scaling starts. At 50m, scaling started when a pod used only 25m, which is 10% of its real limit. The autoscaler never looks at the limit. A limit only caps how high the percentage can ever read (limit divided by request).

## A wrong prediction
We expected about half as many pods after the change. We got 5 pods again, the cap, both before and after.

The reason: the load generator is a closed loop. It sends as fast as it can, so it absorbs whatever capacity exists. Both versions sat far above the 50% target, so both hit the cap. Our reasoning assumed a fixed amount of work. To compare properly we would need a load at a fixed number of requests per second. We did not do that.

## Caveats
- One short run each, in fake model mode. A real model returns bigger responses and holds requests open longer, so memory and thread use could differ.
- Only 3 of the 5 pods showed up in the throttling query, and we did not look into why.
- Our printout of the autoscaler percentage in the second run was wrong (a bad column in a script), so the "about 135%" is calculated from CPU use, not measured.

## Remember
- Size memory limits from the peak. Size CPU requests from real busy use.
- A request is a reservation, a scheduling input, and the base of the autoscaler's percentage.
- A load test that speeds up as you add capacity cannot tell you how many pods a fixed workload needs.
