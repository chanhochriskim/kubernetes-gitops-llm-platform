# deploy/

What Argo CD deploys from Git.

- `app/`: the backend, frontend, ingress and autoscaler (Application `platform-app`).
- `platform/tls/`: the certificate issuers and certificates (Application `tls`).

The other Applications (cert-manager, ingress-nginx, metrics-server, monitoring) watch folders under
`manifests/`, and are all created by the root Application (`manifests/phase2/root-app.yaml`).
The files in `manifests/phase1/` that are not Applications are the hands-on history from Phase 1.
