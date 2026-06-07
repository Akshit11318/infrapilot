---
name: oom-analysis
description: A workload was killed for exceeding its memory limit (OOMKilled / exit code 137).
when_to_use: Use when a container/pod shows OOMKilled, exit code 137, or symptoms of memory pressure / a suspected leak.
triggers:
  - oomkilled
  - oom killed
  - oom
  - out of memory
  - exit 137
  - "137"
  - memory limit
  - memory leak
---

## Goal
Confirm an out-of-memory kill and determine whether the limit is too low or the workload leaks memory.

## Evidence to gather (in order)
1. `inspect_workload` — confirm `reason=OOMKilled` and/or `exit_code=137`, and read `mem_limit` and `restart_count`.
2. `get_workload_stats` — compare current memory usage against the limit (Kubernetes requires metrics-server; if unavailable, say so and rely on inspect + events).
3. `get_recent_events` — look for repeated OOM kills over the window.
4. `get_workload_logs` — check for `JavaScript heap out of memory`, `MemoryError`, allocator messages, or a steady climb before the kill.

## How to interpret
- `OOMKilled` with usage pinned at the limit and a low limit → the **limit is too low** for the workload's working set.
- Memory that climbs steadily across restarts → a **memory leak** in the application.
- A single spike under load → bursty usage that briefly exceeds the limit.

## How to report
Root cause first (limit-too-low vs leak vs spike), cite `reason=OOMKilled`/`exit_code=137`, the limit, and the observed usage as evidence. Recommend a fix (raise the memory limit to X, or fix the leak) clearly labeled as a recommendation. State confidence and the missing signal (e.g. a longer usage history) if any.
