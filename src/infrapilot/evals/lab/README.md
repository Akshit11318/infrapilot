# InfraPilot fault lab

Deliberately broken workloads used for demos and the evaluation harness. Everything here is
**isolated and additive** — it never touches your existing containers, images, or clusters.

## Docker faults (offline)

Isolated under the `infrapilot-lab` compose project, on its own network, with no published
host ports.

```bash
make lab-up     # docker compose -p infrapilot-lab -f .../docker-compose.lab.yml up -d
make lab-down   # tears down ONLY the infrapilot-lab project
```

| Service        | Fault                         | Scenario                |
|----------------|-------------------------------|-------------------------|
| `crashloop`    | exits 1, restarts forever     | crashloop               |
| `memhog`       | exceeds 64m limit -> exit 137 | oom (OOMKilled)         |
| `cpuhog`       | integer busy loop pins a CPU  | high_cpu                |
| `flaky-health` | healthcheck always fails      | unhealthy               |

## Kubernetes faults (requires a cluster; k3d for local dev)

Isolated in the `infrapilot-lab` namespace inside the `infrapilot-demo` k3d cluster (k3s ships
metrics-server, so pod stats work out of the box).

```bash
make k8s-up     # k3d cluster create infrapilot-demo + kubectl apply -f k8s/
make k8s-down   # kubectl delete + k3d cluster delete infrapilot-demo
```

| Pod             | Fault                                   | Scenario       |
|-----------------|-----------------------------------------|----------------|
| `crashloop-pod` | exits 1 -> CrashLoopBackOff             | k8s_crashloop  |
| `oom-pod`       | exceeds 32Mi limit -> OOMKilled         | k8s_oom        |
| `badimage-pod`  | nonexistent image tag -> ImagePullBackOff | k8s_badimage |

> The k3d cluster's API server must be reachable from the Portainer container; register the
> cluster in Portainer via kubeconfig import (rewrite the server host to the host gateway).
> See the project README for the full Kubernetes demo walkthrough.
