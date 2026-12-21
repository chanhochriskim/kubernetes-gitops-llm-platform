# Phase 4: A dashboard as code, and what it can miss

## The idea
A dashboard you build by clicking is lost when the cluster is deleted. A dashboard written as a file in Git comes back every time. That is "dashboards as code".

We wrote one file, `manifests/phase4/monitoring/dashboards/backend-overview.json`. Kustomize turns it into a ConfigMap, and Grafana loads it at startup. After a rebuild, `kubectl apply -k manifests/phase4/monitoring` brings back Prometheus, Grafana and the dashboard together.

The Grafana password is not in that folder on purpose. It is a Secret created from the command line.

## The five panels
| Panel | Question it answers | Comes from |
|---|---|---|
| Memory vs limit | How close is the container to being killed? | the kernel (cAdvisor) |
| CPU throttling | Is the container being held back? | the kernel (cAdvisor) |
| Restarts | Did anything die? | Kubernetes (kube-state-metrics) |
| Error rate | Are users getting errors? | the app |
| Latency | How long do users wait? | the app |

The kernel can tell you about CPU and memory. Only the app can tell you about HTTP errors and wait time.

## Three experiments
**1. Error rate must leave out `/health`.** We sent 20 good `/chat` requests and 5 failing ones. The probes had already called `/health` 366 times, all successful.

| Error rate | Result |
|---|---|
| Including `/health` | 1.3% |
| Excluding `/health` | 20% (5 of 25) |

The probes buried the real failures. The panel filters them out. (These are counts since the pods started. The panel itself uses `rate()` over a window.)

**2. A CPU hog with a 100m limit.** Prediction: about 10 throttled periods per second, no memory change. Result: 9.99 throttled periods per second, 0.1 CPU used, memory flat at 0.35 MB. The kernel gave it 10% of a CPU and paused it the rest of the time.

**3. A memory leak with a 64Mi limit.**
- The fast hog (`tail /dev/zero`) dies in about 10 seconds. Prometheus scrapes every 30 seconds, so it left almost no memory data. Its series had no `container` label at all. (We did not find out why.) The restart counter still caught every death (4 in 107 seconds).
- So we wrote a slow leak (`manifests/phase3/mem-leak.yaml`, about 1 MiB every 5 seconds). It lived about 2 minutes 45 seconds before each kill.
- On the graph, every climb stopped near 27.5 MiB. None reached the 64 MiB limit, but each one ended in a kill.
- Our best explanation (not measured): the script keeps one big string. When it builds the next one it briefly holds both copies, so memory almost doubles for a split second. That spike is shorter than the gap between scrapes.
- The pod name stayed the same through all the restarts. A bare Pod restarts its container in place. A Deployment would replace the whole pod.

## What the graph does not tell you
- Each restart creates a new line, so the legend shows the same pod name many times.
- After a container dies, the graph keeps drawing its last value as a flat line for a while. That is Prometheus carrying the last value forward. It does not mean the container was alive.
- Memory shows the trend. **The restart counter proves the death.** Use both.

## Mistakes we made
- The first memory query returned nothing, because I filtered on the container name `backend`. The container is named `api`. `backend` is the Deployment.
- The first dashboard only worked for the backend pods. We added a **pod regex** box at the top so the same panels work for any pod.
- While viewing, "No data" appeared on every panel. The cause was a fixed time window in the past (before the pod existed), not a broken query. We checked the data in Prometheus and through Grafana's API first, which showed the data and the query were fine.

## Another lesson: a sleeping Mac
The cluster ran slowly for about 30 minutes. Pods stayed in `ContainerCreating`. The power log showed the Mac was sleeping on battery, which freezes the VM. After keeping the Mac awake, the same pods started in 94 seconds. A paused host looks like a broken cluster.

## Remember
- A dashboard in Git survives a rebuild.
- Filter out health checks before you look at error rate.
- Sampling every 30 seconds can miss a fast spike. A counter that only goes up cannot miss it.
- If a panel says "No data", check the time range first.
