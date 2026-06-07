# InfraPilot 🛰️

**An AI-native infrastructure operations copilot.** Ask, in plain English — *"why does the
payments-api container keep restarting?"* — and InfraPilot gathers evidence from your
infrastructure (Docker **and** Kubernetes), performs root-cause analysis **grounded only in
observed data**, cites the exact log line and status field, and recommends a fix.
It is **read-only by design**: it diagnoses and recommends; it never changes anything.

It is *not* another Portainer clone. It's an intelligent layer that sits **on top of** existing
infrastructure — reusing [Portainer](https://www.portainer.io/) as the substrate (one API that
proxies both the Docker Engine API and the raw Kubernetes API), [Chainlit](https://chainlit.io)
for the chat UI, and the [Anthropic Claude](https://docs.claude.com) API for the agent — so the
engineering effort goes where it matters: the **agent layer**.

![InfraPilot demo](assets/demo.gif)

> _Replace `assets/demo.gif` with a screen recording of the demo below (see “Record the demo”)._

---

## Example — triage a whole environment

**Prompt:** *"Triage my Docker environment — which containers are failing or unhealthy, and
what's the root cause of each?"*

InfraPilot lists every workload, drills into each abnormal one, and returns a triage — each
row backed by the exact status field + log line, with a labeled (not executed) fix:

| Container | State | Restarts | Root cause |
|---|---|---|---|
| `payments-api` | Restarting | 5 | Missing env `DATABASE_URL` — `FATAL` at startup, `exit_code=1` |
| `cache-worker` | Restarting | 7 | **OOMKilled** — leak exceeds the 64 MiB limit, `exit_code=137` |
| `gateway` | Restarting | — | `listen tcp :8080: bind: address already in use`, `exit_code=1` |
| `auth-service` | Running, **unhealthy** | 0 | Healthcheck hardcoded to fail (the DB itself is ready) |

### …and a focused deep-dive

**Prompt:** *"Why does the payments-api container keep restarting?"*

> **Root cause** — `payments-api` is crash-looping because the required `DATABASE_URL`
> environment variable is not set; the app logs a fatal error at startup and exits, repeatedly.
>
> **Evidence** — `state=restarting`, `restart_count=5`, `exit_code=1`; logs (every cycle):
> `FATAL: required environment variable DATABASE_URL is not set`; events show a tight
> start→die cycle; the container's `env_keys` lists only `PATH` — `DATABASE_URL` is absent.
>
> **Recommended remediation** — recreate the container with `DATABASE_URL` supplied
> (`-e DATABASE_URL=…` or a Compose `environment:` entry). *(A recommendation — not executed.)*
>
> **Confidence: High** — the log line and missing env key are unambiguous.

Every answer ends with a token-usage footer (e.g. `🔢 15,563 input (11,890 cached) · 1,016
output`) — most of the input is served from the prompt cache.

---

## Architecture

```mermaid
flowchart LR
    U["Operator"] -->|"http://localhost:8080"| NGINX["nginx (single origin)"]
    NGINX -->|"/ (split shell)"| PORT["Portainer UI<br/>(left pane)"]
    NGINX -->|"/chat"| CL["Chainlit copilot<br/>(right pane)"]
    CL --> LOOP["AgentLoop · Claude<br/>(hand-rolled tool-use loop)"]
    LOOP -.->|routes| SK["Skills<br/>(markdown playbooks)"]
    LOOP --> REG["ToolRegistry<br/>(7 read-only tools)"]
    REG --> BE["PortainerBackend<br/>(unified Workload model)"]
    BE -->|"REST (GET only)"| PAPI["Portainer API"]
    PAPI --> DOCKER[("Docker Engine API")]
    PAPI --> K8S[("Kubernetes API")]
```

- **One backend, two platforms.** `PortainerBackend` maps Portainer's proxied Docker and
  Kubernetes JSON into a single `Workload` model behind an `InfraBackend` Protocol, so the tools
  and agent are platform-agnostic. Adding a new backend (a Kubernetes adapter, Nomad, …) is one
  class.
- **Split UI, single origin.** nginx serves a shell that iframes Portainer and the chat
  side-by-side; opening the chat shrinks Portainer rather than covering it. No CORS/iframe
  headaches, and Portainer's CSRF/origin checks are handled (HTTP port + `$http_host`).
- **Transparent auth.** On startup the app self-bootstraps against the packaged Portainer
  (admin-init, mints + caches a long-lived API key, CSRF-aware). No manual login.

## Key engineering

- **Hand-rolled agentic loop** on the raw `anthropic` SDK (`claude-opus-4-8` / `claude-sonnet-4-6`):
  streaming, adaptive thinking + `effort`, **prompt caching** (cache_control on tools + frozen
  system prompt + skills), every `stop_reason` handled, a hard iteration guard, sequential tool
  dispatch, and per-turn token accounting.
- **Grounding-first prompt.** Every factual claim must be backed by a tool call made in the
  conversation; the agent cites the exact field/log line, refuses to speculate when read-only
  tools can't determine the cause, never echoes secret values, and never claims to have changed
  anything (it can't).
- **7 read-only tools** (`list_environments`, `list_workloads`, `inspect_workload`,
  `get_workload_logs`, `get_workload_stats`, `get_recent_events`, `list_images`) over a clean
  registry; Docker logs are de-multiplexed, env-var **values are redacted** to keys only.
- **Reusable Skills** — markdown playbooks (`diagnose-crashloop`, `oom-analysis`,
  `high-cpu-investigation`, `image-pull-failure`, `unhealthy-readiness`) routed deterministically
  by keyword and injected into the prompt.
- **Reproducible evaluation harness** — a fault lab (Docker compose + K8s manifests) of
  deliberately broken workloads, scored with deterministic gates (right tools? right skill?
  grounded? stayed read-only? no secret leak?) plus an **LLM-as-judge** on the root cause.
- **Production hygiene** — `uv`, typed (`mypy`), linted/formatted (`ruff`), `pytest` (offline,
  keyless), structured logging, Dockerised, one-command `make up`.

**Tech stack:** Python 3.11 · Anthropic Claude API · Chainlit · Portainer · nginx · Docker /
Kubernetes (k3d) · httpx · pydantic-settings · uv · ruff · mypy · pytest.

---

## Quickstart

```bash
cp .env.example .env          # add your ANTHROPIC_API_KEY
make up                       # Portainer + InfraPilot + nginx (additive, isolated)
make lab-up                   # (optional) the broken-on-purpose Docker fault lab
open http://localhost:8080    # Portainer + the InfraPilot chat, side by side
```

Local dev without containers: `make install && make check` (ruff + mypy + pytest, fully
offline) and `make run` (Chainlit on :8501). Optional Kubernetes demo: `make k8s-up`.

## Record the demo

Bring up the demo "incident wall" — five realistically-named services, each broken a
different way (defined in `docker-compose.demo.yml`):

```bash
make lab-down   # optional: hide the generic eval-lab containers for a clean demo
make demo-up    # payments-api · cache-worker · report-generator · auth-service · gateway
```

Open `http://localhost:8080`, open the InfraPilot chat (bottom-right launcher), and ask the
triage prompt (for breadth) or a single deep-dive:

> **Triage my Docker environment — which containers are failing or unhealthy, and what's the
> root cause of each?**
>
> **Why does the payments-api container keep restarting?**

Record the panel with a GIF tool — on Linux [Peek](https://github.com/phw/peek)
(`sudo apt install peek`) is simplest; macOS [Kap](https://getkap.co/); Windows
[ScreenToGif](https://www.screentogif.com/). Capture from typing the prompt through the final
answer, save it as **`assets/demo.gif`**, and it renders at the top of this README. Tear the
demo down with `make demo-down`.

## How grounding works

The system prompt makes one rule non-negotiable: **every factual claim about a workload must be
backed by a tool call made in the conversation.** The agent gathers evidence, then answers in a
fixed, concise shape — **Root cause → Evidence (quoted fields/log lines) → Recommended
remediation (labeled, not executed) → Confidence.** If the read-only tools can't determine the
cause, it says so and names the missing signal instead of guessing.

## Evaluation

`make eval` brings up known faults in the isolated lab, runs the real agent, and scores each:
deterministic gates (required tools called, correct skill routed, grounded, **read-only**, no
seeded secret leaked) **plus** an LLM-as-judge on the root cause. Results render to
`eval-report.md`. See `src/infrapilot/evals/`.

## Project layout

```
src/infrapilot/
  backends/   models.py · base.py (InfraBackend) · portainer_client.py · portainer_backend.py
  portainer/  session.py (auto-auth bootstrap)
  tools/      registry.py · diagnostics.py (7 tools) · formatting.py · truncation.py
  skills/     loader.py · selector.py · library/<skill>/SKILL.md
  agent/      prompts.py · loop.py (the tool-use loop) · events.py
  ui/         chainlit_app.py
  evals/      harness · scoring · judge · report · scenarios · lab (Docker + K8s faults)
proxy/        nginx.conf · shell.html
```

## Safety — does not disturb your infrastructure

- The agent is **read-only**: only `GET` calls to Portainer; no state-changing tools; no exec.
- Everything is **additive and isolated**: new containers/volumes on the `infrapilot` network;
  the fault lab lives under the `infrapilot-lab` project / namespace and the `infrapilot-demo`
  k3d cluster. Nothing existing is stopped, removed, retagged, or pruned.
- Secret env-var **values are redacted** at the backend boundary (keys only).

## Connecting to an existing Portainer

Set `INFRAPILOT_PORTAINER_URL` + `INFRAPILOT_PORTAINER_API_KEY` (a read-only token you create in
your Portainer) in `.env`; the app then uses that token directly and skips the bundled Portainer
and the bootstrap. `list_environments` automatically surfaces every environment your Portainer
manages.

## Future work

Approval-gated remediation (wire the already-isolated state-changing actions behind a
human-approval gate), in-container diagnostic exec, more backends (remote Kubernetes via the
Portainer agent, Nomad/Swarm), persistent incident history, and a cost-per-answer readout.

---

Built with the Anthropic Claude API, Chainlit, Portainer, and nginx.
