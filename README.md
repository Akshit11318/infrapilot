# InfraPilot 🛰️

**An AI-native infrastructure operations copilot.** Ask, in plain English, *“why does this
pod keep restarting?”* — InfraPilot gathers evidence from your infrastructure (Docker **and**
Kubernetes), performs root-cause analysis **grounded only in observed data**, cites the exact
log line or status field, and recommends a fix. It is **read-only by design**: it diagnoses
and recommends; it never changes anything.

It is not another Portainer clone. It is an intelligent layer that sits *on top of* existing
infrastructure — reusing [Portainer](https://www.portainer.io/) as the substrate (one API that
proxies both the Docker Engine API and the raw Kubernetes API), [Chainlit](https://chainlit.io)
for the chat UI, and the [Anthropic](https://docs.claude.com) Claude API for the agent — so the
engineering effort goes into the **agent layer**: a hand-rolled tool-use loop, reusable
operational *skills*, a grounding prompt, and a reproducible evaluation harness.

## Architecture

```mermaid
flowchart LR
    U["Operator"] -->|"http://localhost:8080"| NGINX["nginx (single origin)"]
    NGINX -->|"/"| PORT["Portainer UI<br/>(copilot bubble injected)"]
    NGINX -->|"/chat"| CL["Chainlit copilot"]
    CL --> LOOP["AgentLoop · Anthropic Claude<br/>(streaming tool-use loop)"]
    LOOP -.->|routes| SK["Skills<br/>(markdown playbooks)"]
    LOOP --> REG["ToolRegistry<br/>(7 read-only tools)"]
    REG --> BE["PortainerBackend<br/>(unified Workload model)"]
    BE -->|"REST (GET only)"| PAPI["Portainer API"]
    PAPI --> DOCKER[("Docker Engine API")]
    PAPI --> K8S[("Kubernetes API")]
```

- **Single origin:** nginx serves Portainer as the main screen and uses `sub_filter` to inject
  the Chainlit *copilot* widget into the page, so you watch the dashboard and chat in one view —
  no CORS or iframe headaches.
- **Transparent auth:** on startup the app self-bootstraps against the packaged Portainer
  (creates the admin, mints + caches a long-lived API key). No manual login step.
- **One backend, two platforms:** `PortainerBackend` maps Portainer's proxied Docker and
  Kubernetes JSON into a single `Workload` model, so the tools and agent are platform-agnostic.

## Quickstart

```bash
cp .env.example .env          # then add your ANTHROPIC_API_KEY
make up                       # starts Portainer + InfraPilot + nginx (additive, isolated)
make lab-up                   # (optional) spin up the broken-on-purpose Docker fault lab
open http://localhost:8080    # Portainer dashboard with the InfraPilot chat bubble
```

Ask the bubble: *“why does the crashloop container keep restarting?”* or
*“diagnose the oom-pod in the infrapilot-lab namespace.”*

### Local development (no containers)

```bash
make install   # uv sync
make check     # ruff + mypy + pytest (runs fully offline, no API key needed)
make run       # run the Chainlit app directly on http://localhost:8501
```

## How grounding works

The system prompt makes one rule non-negotiable: **every factual claim about a workload must be
backed by a tool call made in the conversation.** The agent gathers evidence
(`list_workloads → inspect_workload → get_workload_logs`, plus stats/events as needed), then
answers in a fixed shape — **Root cause → Evidence (quoting `exit_code=137`, `reason=OOMKilled`,
the failing log line) → Recommended remediation (labeled, not executed) → Confidence.** If the
read-only tools can't determine the cause, it says so and names the missing signal rather than
guessing.

## Skills

Reusable operational playbooks (`src/infrapilot/skills/library/*/SKILL.md`) are routed
deterministically by keyword and injected into the prompt: `diagnose-crashloop`,
`oom-analysis`, `high-cpu-investigation`, `image-pull-failure`, `unhealthy-readiness`.

## Evaluation

A pytest harness (`make eval`) brings up known faults in an isolated lab, runs the real agent,
and scores the result with deterministic gates (did it call the right tools? select the right
skill? stay read-only? avoid leaking secrets?) plus an LLM-as-judge on the root cause. See
`src/infrapilot/evals/`.

## Safety — does not disturb your Docker setup

- The agent is **read-only**: only `GET` calls to Portainer; no state-changing tools; no exec.
- Everything is **additive and isolated**: new containers/volumes on the `infrapilot` network;
  the fault lab lives under the `infrapilot-lab` compose project / Kubernetes namespace and the
  `infrapilot-demo` k3d cluster. Nothing existing is stopped, removed, retagged, or pruned.
- Secret env-var **values are redacted** at the backend boundary (keys only).

## Project layout

```
src/infrapilot/
  backends/   models.py · base.py (InfraBackend) · portainer_client.py · portainer_backend.py
  portainer/  session.py (auto-auth bootstrap)
  tools/      registry.py · diagnostics.py (7 tools) · formatting.py · truncation.py
  skills/     loader.py · selector.py · library/<skill>/SKILL.md
  agent/      prompts.py · loop.py (the tool-use loop) · events.py
  ui/         chainlit_app.py (copilot)
  evals/      harness · scoring · judge · report · scenarios · lab
proxy/        nginx.conf · copilot-inject.html
```

## Future work

Approval-gated remediation (wire the already-isolated state-changing actions behind a
human-approval gate), in-container diagnostic exec, more backends (remote Kubernetes via the
Portainer agent, Nomad/Swarm), and persistent incident history.

---

Built with the Anthropic Claude API, Chainlit, Portainer, and nginx.
