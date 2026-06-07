---
name: diagnose-crashloop
description: A workload repeatedly exits and is restarted (Docker exit-loop or Kubernetes CrashLoopBackOff).
when_to_use: Use when a container/pod keeps restarting, restart_count is climbing, or the state flips between running and exited/CrashLoopBackOff.
triggers:
  - keeps restarting
  - keep restarting
  - won't stay up
  - wont stay up
  - crash loop
  - crashloop
  - crashloopbackoff
  - restarting
  - restart loop
---

## Goal
Identify why the workload cannot stay running and report the root cause with evidence.

## Evidence to gather (in order)
1. `inspect_workload` — read `state`, `restart_count`, `exit_code`, `reason`, and (Docker) `health`. A climbing `restart_count` plus `reason=CrashLoopBackOff` or repeated exits confirms the loop.
2. `get_workload_logs` (use `previous=true` for Kubernetes to read the crashed instance) — read the FINAL lines before exit: a stack trace, `FATAL`/`panic`, a missing env var/config, or `bind: address already in use`.
3. `get_recent_events` — confirm the restart cadence (repeated die/start or BackOff events).

## How to interpret
- `exit_code=0` but still restarting → the process exits cleanly then is restarted (bad CMD / one-shot command used as a long-running service).
- Non-zero `exit_code` + a traceback/fatal line in the logs → application error; quote the exact line.
- `reason=OOMKilled` or `exit_code=137` → route to the **oom-analysis** skill.
- `reason=ImagePullBackOff`/`ErrImagePull` → route to the **image-pull-failure** skill.
- `bind: address already in use` → a port conflict; cross-check exposed ports via `inspect_workload`.

## How to report
State the single most likely root cause, quote the exact log line / field (`exit_code`, `restart_count`, `reason`) as evidence, then give a **recommended** remediation the operator can apply (you do not execute it). Note your confidence and what would raise it.
