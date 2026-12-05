# EvoAgent-AI

**Self-evolving agent skills with objective evaluation, persistent experience and governed deployment.**

EvoAgent-AI turns agent experience into candidate procedural skills, checks them against independent evaluation data, and requires an explicit operator promotion before changing live behavior. It is an independent production-oriented reference platform demonstrating self-evolution without model-weight retraining or unrestricted self-modifying code.

![Platform architecture](docs/graphics/architecture.svg)

## Why self-evolving agents?

Static agents repeat failure patterns. EvoAgent records trajectories, preserves skill lineage, searches or proposes improvements, tests a candidate against an active baseline and permits rollback. The concrete executable domain in this release is structured text-field extraction; it provides a verifiable environment rather than simulated generic intelligence.

| Capability | Implementation |
|---|---|
| Procedural skills | Strict declarative configuration and immutable versions |
| Experience memory | Persisted trajectories and operator-labelled feedback |
| Skill discovery | Exhaustive search over 360 bounded configurations |
| Model-assisted evolution | Optional OpenAI-compatible JSON skill proposer using development data |
| Evaluation | Paired exact-match accuracy, abstention errors, slice-level and paired regression checks |
| Leakage defense | Exact task fingerprints, split overlap prevention, single-use holdout |
| Governance | Operator approval, compare-and-swap promotion and rollback |
| Observability | Audit events and per-tenant metrics |
| Deployment | FastAPI, SQLite WAL, Docker, Compose, CI |

## Quick start

```bash
git clone https://github.com/suhasagg/EvoAgent-AI.git
cd EvoAgent-AI
python -m venv .venv
source .venv/bin/activate
pip install -e '.[test]'
export EVO_DB="$(mktemp -d)/evo.db"
python examples/demo.py
pytest -q
```

The end-to-end demo creates a baseline, registers a dataset, executes and labels an episode, evolves a candidate, evaluates it, explicitly promotes it and then rolls back. It uses deterministic search and requires no external key. Use a fresh database each time because protected evaluation sets are single-use.

## System design and evolution loop

![Learning loop](docs/graphics/evolution.svg)

Serving and learning are distinct. The live agent reads the active version, plans an extraction, observes matches and verifies the answer or abstains. Its trace is stored with the exact skill version. The learning plane cannot change serving behavior merely by generating a candidate.

![Agent execution](docs/graphics/execution.svg)

### Procedural memory

![Memory](docs/graphics/memory.svg)

Each episode stores task, output, trace, version and creation time. Operators attach immutable expected outcomes. Labelled development memory is merged into training with curated examples taking precedence over duplicate feedback, and can also be supplied to the model proposer. A protected holdout instance cannot be labelled into development memory.

### Candidate discovery

Search enumerates 15 nonempty separator subsets, three Boolean normalization options and three duplicate policies. The training score ranks exact matches first, then abstention false positives. The optional LLM proposer receives training failures, a typed schema and recent labelled memory; it returns one validated configuration. Neither proposer receives held-out cases through its interface. Candidates must improve training accuracy before they are evaluated.

```bash
export EVO_MODEL=your-compatible-model
export EVO_MODEL_KEY=your-provider-key
export EVO_MODEL_URL=https://api.openai.com/v1
# Use a fresh registered dataset ID:
evoagent evolve DATASET_ID --proposer llm
```

Provider calls use an operator-configured endpoint; the serving agent has no arbitrary network tools. Do not send sensitive memory to an unapproved provider.

### Regression gates

![Evaluation gates](docs/graphics/evaluation.svg)

The same held-out examples evaluate both active and candidate skills. Promotion eligibility requires:
- At least five percentage points improvement in exact-match accuracy.
- No increased false positives on examples where abstention is expected.
- No decrease in correct count in any evaluation group.
- No previously correct held-out instance may become incorrect.
- A fresh protected dataset, with exact-instance overlap checks.

These are deterministic empirical checks, not statistical confidence or guarantees about novel domains. The committed demo dataset is public synthetic data and is not an independent benchmark.

### Versioned deployment

![Promotion and rollback](docs/graphics/deployment.svg)

A candidate remains inactive until an operator explicitly promotes it. The registry validates a passing trial against the current version and uses a transactional compare-and-swap update. Rollback can restore a previous deployed version without erasing lineage. Every run pins its original skill version.

### Tenant and trust boundaries

![Security](docs/graphics/security.svg)

Runner keys permit execution only. Operator keys permit feedback, evolution, promotion, rollback and audit. Dataset registration is restricted to the trusted local CLI. The database stores audit records, skills, deployments, trials, datasets and experiences; it must be protected.

## HTTP API and Docker

```bash
cp .env.example .env
# Replace both role secrets.
docker compose up --build -d
curl http://localhost:8000/readyz
```

Swagger UI: http://localhost:8000/docs

| Method | Path | Role |
|---|---|---|
| POST | /v1/run | Runner / operator |
| POST | /v1/episodes/{id}/feedback | Operator |
| GET | /v1/skills | Operator |
| POST | /v1/evolve | Operator |
| POST | /v1/skills/{id}/promote | Operator |
| POST | /v1/rollback | Operator |
| GET | /v1/audit | Operator |
| GET | /v1/metrics | Operator |

Example task:
```bash
curl -s http://localhost:8000/v1/run \
  -H "Authorization: Bearer replace-with-random-runner-key" \
  -H "Content-Type: application/json" \
  -d '{"field":"email","text":"email: demo@example.test"}'
```

Register evaluation data on the same Docker volume using the trusted CLI:
```bash
docker compose cp examples/dataset.json evo:/tmp/dataset.json
docker compose exec evo evoagent --tenant demo register /tmp/dataset.json
```

Use the returned dataset identifier in POST /v1/evolve with proposer search or llm. Inspect the returned evaluation report. To promote, POST to /v1/skills/CANDIDATE_ID/promote with JSON containing expected_active equal to the trial base ID. To roll back, POST /v1/rollback with expected_active and target.

## Storage and concurrency

![Data model](docs/graphics/data.svg)

SQLite WAL is the durable single-node store. Transactional registry changes prevent stale promotions. The candidate and its evaluation report are committed atomically. Audit sequence numbers allow pagination. A run already in progress continues on its pinned version.

## Source layout

```
evoagent/
  agent.py       bounded execution and trajectories
  domain.py      typed tasks, skills and datasets
  evaluate.py    exact-match metrics and regression gates
  propose.py     finite search and optional LLM proposal
  service.py     execution and learning orchestration
  store.py       durable registry, memory, deployment and audit
  api.py         authenticated HTTP interface
  cli.py         trusted operator interface
examples/        synthetic dataset and executable demonstration
tests/           evolution, leakage, roles and rollback checks
docs/            architecture, operations, security and SVG graphics
```

## Research context

Inspired by [EvoAgentBench (2026)](https://arxiv.org/abs/2607.05202), [MetaSkill-Evolve (2026)](https://arxiv.org/abs/2607.05297), [MemEvolve (ICML 2026)](https://proceedings.mlr.press/v306/zhang26fa.html) and [SkillWeaver](https://osu-nlp-group.github.io/SkillWeaver/). These motivate reusable procedural knowledge and measuring improvement on unseen instances. This implementation is independent; it does not reproduce their benchmarks or claimed results.

## Deployment readiness and roadmap

Read [architecture](docs/ARCHITECTURE.md), [security](docs/SECURITY.md) and [operations](docs/OPERATIONS.md). Current scope: a bounded extraction domain, static role credentials, single-node storage, synchronous evolution and deterministic evaluation. Not implemented: online canary routing, RL/fine-tuning, vector memory, hierarchical autonomous subagents, native MCP, distributed task scheduling, arbitrary generated skills, OIDC and external telemetry exporters. Deploy only after independent quality, security, load and operational verification.
