---
name: unhealthy-readiness
description: A workload runs but fails its health/readiness checks (Docker healthcheck unhealthy or Kubernetes readiness/liveness failing).
when_to_use: Use when a container is marked unhealthy, a pod never becomes ready, or health/readiness/liveness probes are failing.
triggers:
  - unhealthy
  - health check
  - healthcheck
  - readiness
  - liveness
  - probe
  - not ready
  - never ready
---

## Goal
Determine why the workload's health/readiness check is failing even though the process is running.

## Evidence to gather (in order)
1. `inspect_workload` — read `health` (Docker) or `ready` + `conditions` (Kubernetes), and the `state`. A running workload with `health=unhealthy` or `ready=false` confirms a probe failure.
2. `get_workload_logs` — look for the app failing to bind/serve the probe endpoint, slow startup, dependency timeouts, or errors around the probe interval.
3. `get_recent_events` — Kubernetes surfaces `Readiness probe failed` / `Liveness probe failed` events with the probe target; quote them.

## How to interpret
- Probe targets a port/path the app does not actually serve → **misconfigured probe** (wrong port/path).
- App logs show slow startup → probe `initialDelay`/timeout is **too aggressive**.
- App logs show a failing dependency → the workload is genuinely **not ready** (downstream/dependency issue).

## How to report
State whether the probe is misconfigured or the workload is genuinely unhealthy, citing the `health`/`ready` field, the probe target, and the relevant log line / event as evidence. Recommend the fix (correct the probe port/path, relax the delay, or address the dependency) — labeled as a recommendation. Note confidence.
