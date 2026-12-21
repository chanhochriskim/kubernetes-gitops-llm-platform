# kubernetes-gitops-llm-platform

A hands-on project to learn how Kubernetes actually works, by running a small three-tier app (Next.js, FastAPI, PostgreSQL) on a local multi-node cluster and treating Kubernetes as a distributed operating system.

Every step maps a cluster concept back to the operating-system idea underneath it: containers are processes, resource limits are cgroup settings, the scheduler is a cluster-wide CPU scheduler, and an out-of-memory kill is the kernel OOM killer. The goal is to understand the system, not just to get an app deployed.

## Who this is for and why it exists

I am a CS student (Purdue, class of 2027) with a background in systems programming (a Unix shell and a C compiler), backend services, and GenAI pipelines. I have used Kubernetes as a consumer, for example to pull storage credentials and thread dumps from clusters during an internship. This project fills the gap: how the cluster works inside, how to run services on it reliably, and how to see what it is doing.

The project is also a record of how I learn. I predict what will happen before running each step, then compare, and the notes keep the wrong guesses.

## Skills this project builds

| Area | What I practice here |
|---|---|
| Kubernetes fundamentals | Control plane components, the reconcile loop, scheduling, Deployments, Services, StatefulSets, probes, rolling updates and rollback |
| Linux and OS internals | Namespaces, cgroups v2, PID mapping between host and container, the OOM killer, CPU throttling |
| Config and secrets | ConfigMaps, Secrets, env vars vs mounted files, what base64 does and does not protect |
| State and storage | PersistentVolumes and claims, StatefulSets, how data survives pod replacement |
| Networking | Pod IPs, Services, cluster DNS, ingress, TLS certificates |
| GitOps and delivery | Git as the source of truth, Argo CD, drift detection and self-healing |
| Reliability and scaling | Requests and limits, autoscaling with HPA, load testing, failure testing |
| Observability | Prometheus metrics, Grafana dashboards, reading saturation and error signals |
| Working with AI models | A FastAPI service that calls a hosted model, API key handling, how model workloads behave under resource limits |
| Engineering habits | Small commits, documentation written as I go, testing claims by running them |

## Why these skills matter

Platform, SRE, DevOps and backend roles use the same few ideas: declarative configuration, automated delivery from Git, resource limits that match what the kernel enforces, and visibility into running systems. Being able to explain why a pod was OOM-killed, or why a rollout stalled, from the kernel up to the YAML is the kind of understanding that separates running `kubectl apply` from operating a cluster. That is the level I am working toward, and the repository shows each step with evidence rather than just the final config.

## Stack

- Cluster: Kind (3 nodes: 1 control plane, 2 workers), on Colima and Docker
- App: static nginx frontend (Next.js planned), FastAPI backend, PostgreSQL
- Ingress and TLS: Ingress-NGINX, cert-manager (self-signed)
- GitOps: Argo CD
- Scaling: metrics-server, Horizontal Pod Autoscaler
- Observability: Prometheus, Grafana

## Roadmap and status

**Phase 0: Cluster anatomy** (done)
- [x] Multi-node Kind cluster from a config file
- [x] Traced one pod end to end: API server, scheduler, kubelet, containerd
- [x] Found a container's process, namespaces and cgroup on the node
- [x] Read CPU and memory limits back from cgroup files

**Phase 1: Declarative app and ingress** (core done)
- [x] Deployments, ReplicaSets and Services
- [x] Readiness and liveness probes (readiness tested by breaking a pod)
- [x] Rolling update, a deliberately broken update, and rollback
- [x] ConfigMaps and Secrets
- [x] PostgreSQL as a StatefulSet with a persistent volume
- [x] FastAPI backend with a chat endpoint (fake mode for testing; real mode calls OpenRouter)
- [x] Frontend: a static page served by nginx that proxies `/api/` to the backend (Next.js can replace it later)
- [x] Ingress-NGINX (v1.15.1, vendored with a kustomize patch) routing `app.local` to the frontend
- [x] HTTPS with cert-manager (self-signed CA; tested with curl, browser step skipped)
- [x] Real model calls through OpenRouter free models, with the key in a Secret, timeouts and error handling
- [x] Liveness failures reproduced under load with a slow stub model: a blocking `/health` caused restarts and refused requests; making it async removed both (0 of 1,520 failed)
- [ ] Not done: wiring the backend to Postgres

**Phase 2: GitOps** (in progress)
- [x] Argo CD v3.6.1 installed (dex and notifications scaled to 0 to save memory)
- [x] An Application watching `deploy/app` on `main`; the app deployed with no `kubectl apply`
- [x] Drift tested: with self-heal off Argo CD only reports it; with self-heal on it reverts a manual scale in about 2 seconds and recreates a deleted Service in about 6 seconds
- [x] Changed the app by committing to Git (frontend replicas 2 to 3); Argo CD deployed it about 80 seconds after the push (Git is polled)
- [x] Everything under Argo CD with an app-of-apps pattern: one root Application creates Applications for cert-manager, ingress-nginx, metrics-server, the certificates, the app and monitoring. Rebuilt from a deleted cluster with only the bootstrap steps; all 7 Applications reached Healthy, HTTPS and a chat request worked through the ingress. Found and fixed two upstream traps on Kind (admission Jobs with a zero TTL, and a LoadBalancer Service that never gets an IP)

**Phase 3: Resources and scaling** (in progress)
- [x] Memory limit exceeded: OOMKilled, exit code 137, kernel counters read from `memory.events`
- [x] CPU limit exceeded: throttling, about 10% of a CPU at a 100m limit, read from `cpu.stat`
- [x] QoS classes: BestEffort, Burstable and Guaranteed map to `oom_score_adj` 1000, 994 and -997, read from `/proc`
- [x] metrics-server and an HPA on the backend (50% CPU target, 2 to 5 pods), tested with a simple in-cluster load generator (not Locust); scale-up took 1 to 2 minutes, scale-down was clearly slower (5 minute stabilization window)
- [x] Found and fixed a GitOps trap: Argo CD self-heal and the HPA fought over `replicas`; the HPA now owns it and the HPA lives in `deploy/app/`
- [x] Requests and limits on the backend and frontend set through Git; Argo CD rolled them out and the cgroup files matched

**Phase 4: Observability** (in progress)
- [x] Minimal Prometheus, kube-state-metrics and Grafana, rendered from Helm charts into `manifests/phase4/monitoring/`
- [x] Read CPU throttling and memory from Prometheus (cAdvisor); a throttled CPU hog sits at 10 throttled periods per second
- [x] Backend instrumented with `prometheus-client`: requests by status code and latency, scraped from `/metrics`; measured a 17.9% error rate on a mixed test (5 of 28 requests)
- [x] Dashboard as code: one JSON file in Git becomes a Grafana dashboard (memory against the limit, CPU throttling, restarts, error rate without `/health`, latency); a pod filter box lets it show any pod
- [x] Tested the panels by causing each problem: the error rate was 1.3% with `/health` included and 20% without it (5 of 25 requests); a CPU hog read 9.99 throttled periods per second; a slow memory leak was killed 4 times while the graph never showed it above about 27.5 MiB (the limit is 64), so the restart counter is the reliable signal
- [x] Tuned from measured load: backend CPU request 50m to 100m (about 130m used per pod under `/chat` load; the autoscaler percentage is usage divided by the request). One short run in fake mode, and the pod count did not change because the load generator is a closed loop, so a fixed-rate comparison is not done

## Things I have verified by running them

- Each Kind node is a Docker container, and none of the Kubernetes processes are visible from macOS, because they live inside the Linux VM.
- A container's process has one PID on the node and PID 1 inside the pod. The namespaces differ for pid, net, mnt, uts, ipc and cgroup.
- A `64Mi` memory limit appears as `memory.max = 67108864`, and a `100m` CPU limit as `cpu.max = 10000 100000`.
- Deleting a pod owned by a Deployment is repaired within about a second. A bare pod is not.
- A readiness failure removes a pod from the Service without restarting it.
- An update to a nonexistent image stalls, while the old pods keep serving traffic.
- When every worker thread waits on a slow model, a blocking health check fails and Kubernetes restarts healthy pods. CPU-based autoscaling does not see the queue.
- A Secret is only base64-encoded. Env vars from a ConfigMap do not change in a running pod, but mounted files do.
- Database rows survive deleting the Postgres pod, because the data is on a volume.

## Layout

- `cluster/`: Kind cluster config
- `manifests/`: Kubernetes manifests, grouped by phase (also holds the Argo CD Applications in `manifests/phase2/applications/`)
- `deploy/`: what Argo CD deploys from Git: `deploy/app/` (backend, frontend, ingress, autoscaler) and `deploy/platform/tls/` (issuers and certificates)
- `blog/`: plain-language notes for each step, read in order (start with `blog/README.md`)
- `docs/`: more technical notes on setup and cluster internals

## Running it

Requirements: macOS or Linux, Colima (or another Docker runtime), `kind`, `kubectl`, `helm`.

```
colima start --cpu 4 --memory 5 --disk 30
kind create cluster --config cluster/kind-config.yaml

# build the two images and load them into the cluster (they are not on a registry)
docker build -t chat-backend:0.4 backend/
docker build -t web-frontend:0.1 frontend/
kind load docker-image chat-backend:0.4 web-frontend:0.1 --name k8s-os

# install Argo CD, create the one Secret that is not in Git, then apply the root Application
kubectl apply --server-side -k manifests/phase2/argocd
kubectl create namespace monitoring
kubectl create secret generic grafana-admin -n monitoring \
  --from-literal=admin-user=admin --from-literal=admin-password='<pick a throwaway>'
kubectl apply -f manifests/phase2/root-app.yaml
```

Argo CD then installs everything else from Git: cert-manager, ingress-nginx, metrics-server, the certificates, the app and the monitoring stack. Wait for Argo CD's pods to be ready before the last command. (The first Phase 0 and 1 steps used `manifests/phase0/` and `manifests/phase1/` by hand.)

Secrets are never committed. Manifests that need one say so in a comment, and the Secret is created from the command line.

To free disk space afterward:

```
kind delete cluster --name k8s-os
docker system prune -af --volumes
colima delete --data
```

The project is sized for an 8 GB laptop: the VM is capped at 4 CPUs, 5 GB of RAM and 30 GB of disk, and the cluster is deleted at the end of each session. Everything is rebuilt from the files in this repo.
