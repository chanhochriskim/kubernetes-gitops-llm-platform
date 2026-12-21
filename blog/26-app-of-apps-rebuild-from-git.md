# Phase 2 finish: the whole platform from Git (app of apps)

## The problem
Argo CD only managed the app (backend and frontend). Everything else, like metrics-server, monitoring, ingress and cert-manager, was installed by hand with `kubectl apply`. After deleting the cluster, you had to remember all of it.

## The idea: an Application that creates Applications
- One **Application per component**, each watching its own folder in Git (`manifests/phase2/applications/`).
- One **root Application** that watches that folder. Applying the root is the only thing done by hand after Argo CD is installed.

The rebuild is now:
1. Create the cluster, build and load the two images, install Argo CD.
2. Create the `monitoring` namespace and the `grafana-admin` Secret (never in Git).
3. `kubectl apply -f manifests/phase2/root-app.yaml`.

We ran exactly this on a deleted and recreated cluster. Argo CD came up in about 2.5 minutes. After the fixes below, all 7 Applications were Healthy. We checked: no stuck pods, the page over HTTPS (certificate from `local-ca`), a chat request through the ingress, the autoscaler reading CPU, the dashboard in Grafana, and 17 Prometheus targets up.

## Three problems, and what they taught
**1. Custom resources need their types first.** `tls.yaml` makes a `ClusterIssuer`, a type that cert-manager adds. Applying it before cert-manager fails with "no matches for kind". We used two tools: sync waves (a number on each Application) and retries.

**2. Waves between Applications need a health rule.** Out of the box, Argo CD 3 did not judge an Application's health, so waves did not wait. We added the documented health rule to `argocd-cm`. After that, `root` really did wait ("waiting for healthy state of Application/ingress-nginx"). But the wave 1 Applications were still created only 5 seconds after wave 0, while wave 0 was Progressing. We do not know why. In the end, retries made the order safe. Do not rely on waves alone.

**3. Two upstream details that Argo CD turned into loops or stalls.**
- The two ingress-nginx admission Jobs have `ttlSecondsAfterFinished: 0`, so Kubernetes deletes them the moment they finish. Argo CD saw "in Git, missing in cluster", recreated them, and so on. We removed the TTL with a kustomize patch.
- The controller Service is type `LoadBalancer`, and on Kind its external IP stays `<pending>` forever. Argo CD reports a LoadBalancer without an IP as Progressing, so the app could never be Healthy, and it blocked later waves. Traffic comes in through hostPort 80/443 on the node, so we switched the Service to `NodePort`.

We expected a different trap (a webhook certificate that is filled in after install, which could look like drift). It did not appear.

## A wrong prediction about order
We assumed waves would hold back later Applications until earlier ones were healthy. That was only partly true, as described above.

## Notes
- The Ingress moved into `deploy/app/`. The issuers and certificates moved to `deploy/platform/tls/` (`blog/16` mentions the old path `manifests/phase1/tls.yaml`).
- The `monitoring` Application is in the last wave. Grafana needs the Secret that we create by hand, so on a fresh rebuild it may stay Progressing until the Secret exists.
- This is still one test. We ran the rebuild once.

## Remember
- "Everything from Git" is only true if you rebuild from nothing and it works.
- Argo CD compares Git to the cluster. Anything that changes or deletes itself (a Job with a TTL) looks like drift. Anything that waits for a cloud (a LoadBalancer) never looks finished on Kind.
- Retries make ordering safe. Ordering hints make it faster.
