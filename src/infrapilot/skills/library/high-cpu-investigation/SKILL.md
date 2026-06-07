---
name: high-cpu-investigation
description: A workload is consuming excessive CPU (busy loop, runaway process, hot path).
when_to_use: Use when a container/pod is pinning CPU, is slow/unresponsive, or you suspect a busy loop or runaway process.
triggers:
  - high cpu
  - cpu spike
  - pinning cpu
  - 100% cpu
  - cpu usage
  - busy loop
  - slow
  - unresponsive
---

## Goal
Confirm which workload is consuming CPU and characterise why.

## Evidence to gather (in order)
1. `list_workloads` — get an overview of what is running in the environment.
2. `get_workload_stats` — read CPU usage for the suspect workload (Docker reports percent; Kubernetes reports millicores via metrics-server). A value near or above one full core indicates a hot workload.
3. `get_workload_logs` — correlate the CPU burn with what the app is doing (a tight loop, repeated retries, a stuck job).
4. `get_recent_events` — check whether a recent (re)start or deploy coincides with the spike.

## How to interpret
- CPU pinned near 100% of a core with no useful log progress → a **busy loop / runaway process**.
- High CPU correlated with request volume in the logs → legitimate load (consider scaling), not a bug.
- A spike right after a restart/deploy → likely introduced by the new revision.

## How to report
Name the workload and the measured CPU as evidence, state the most likely cause (busy loop vs load vs regression), and recommend a next step (profile the hot path, scale, or roll back) — labeled as a recommendation. Note that without in-container process inspection you are reasoning from stats + logs, and say what would confirm it.
