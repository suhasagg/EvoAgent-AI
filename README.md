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

### High-level architecture: serving, learning, evaluation and governance

EvoAgent separates the fast serving path from the slower evolution path. Serving pins a procedural skill version and executes a bounded plan/observe/verify pipeline. Learning proposes a new declarative configuration using development evidence, then an objective evaluator compares it with the baseline. Only a distinct operator action changes the registry pointer.

```mermaid
flowchart TB
    R[Runner or application] --> API[FastAPI and role checks]
    OP[Operator] --> API
    CUR[Trusted dataset curator CLI] --> DATA[(Registered datasets)]
    subgraph SERVE[Serving plane]
      PIN[Read active skill version] --> AG[Plan observe verify]
      AG --> OUT[Answer or abstention]
      AG --> EP[(Episode memory)]
    end
    API --> PIN
    REG[(Version registry and active pointer)] --> PIN
    OUT --> R
    API --> FB[Immutable feedback]
    FB --> EP
    subgraph LEARN[Learning plane]
      TRAIN[Curated training plus labelled memory] --> PROP[Finite search or LLM proposer]
      PROP --> FREEZE[One selected candidate]
      FREEZE --> EVAL[Paired holdout evaluation]
      EVAL --> GATE[Accuracy and regression gates]
    end
    EP --> TRAIN
    DATA -->|Development examples| TRAIN
    DATA -->|Protected examples| EVAL
    REG -->|Baseline| PROP
    REG -->|Baseline| EVAL
    GATE --> TRIAL[(Immutable candidate and trial)]
    API --> PROM[Explicit operator promotion or rollback]
    TRIAL --> PROM
    PROM -->|Compare and swap| REG
    PROM --> AUD[(Audit and deployment records)]
```

The diagram shows logical responsibilities in one application and SQLite database, not separately deployed microservices. The remote model, when enabled, is a candidate proposer only. It does not serve arbitrary tasks, access the registry, control the evaluator or approve its own changes.

### Component-level architecture

| Component | Implementation | Design responsibility |
|---|---|---|
| API and role checks | [api.py](evoagent/api.py) | Bearer identity, runner/operator separation and tenant routing |
| Declarative skill contract | [domain.py](evoagent/domain.py) | Strict task, skill, feedback and dataset schemas |
| Serving agent | [agent.py](evoagent/agent.py) | Key-value extraction with plan, observation and verification traces |
| Experience memory | [store.py](evoagent/store.py) | Version-tagged episodes, immutable operator feedback, protected-instance checks |
| Candidate discovery | [propose.py](evoagent/propose.py) | Enumerate finite skills or call a configured LLM |
| Evolution coordinator | [service.py](evoagent/service.py) | Merge training evidence, pin baseline, select candidate and evaluate |
| Evaluation engine | [evaluate.py](evoagent/evaluate.py) | Exact match, false positives, slice metrics, paired regressions |
| Version registry | [store.py](evoagent/store.py) | Immutable versions, lineage, trial reports, transactional active pointer |
| Deployment governance | [store.py](evoagent/store.py) | Passing-trial authorization, compare-and-swap promotion and rollback |
| Curator CLI | [cli.py](evoagent/cli.py) | Trusted local dataset registration and administrative operations |
| Reproducible demo | [examples/demo.py](examples/demo.py) | Execute, label, evolve, promote and restore baseline |

### Serving path: the agent's low-level execution architecture

A skill is a typed configuration containing permitted separators, case normalization, quote stripping, whitespace normalization and duplicate handling. It is a versioned behavioral policy, not generated executable code or a trained neural network.

```mermaid
sequenceDiagram
    participant R as Runner
    participant A as API
    participant S as Service
    participant D as Registry and memory
    participant X as Agent engine
    R->>A: POST task
    A->>S: Authenticated tenant and validated task
    S->>D: Read active skill ID and body
    D-->>S: Immutable pinned version
    S->>X: Execute skill on task
    X->>X: Plan target and separators
    X->>X: Observe matching lines
    X->>X: Verify duplicate policy
    X-->>S: Answer or null and trace
    S->>D: Store episode with pinned skill ID
    S-->>R: Episode ID, version, answer and trace
```

Execution scans lines and selects the earliest allowed separator in each line, preferring a longer separator when positions tie. The normalized key must exactly match the requested field. Values are bounded and optionally normalized. Duplicate policy chooses first, last or abstains on conflicting values. No match yields null.

Example: the task asks for email and the text is EMAIL=demo@example.test. The bootstrap skill (colon separator, case-sensitive) abstains. A candidate with equals support and case normalization returns the value. If it also preserves colon behavior on protected baseline cases, it can pass the regression gate. The demonstration is intentionally bounded; more domains need their own validated executor and task/evaluation contracts.

### Learning sequence: from episode to promoted version

```mermaid
sequenceDiagram
    participant O as Operator
    participant S as Evolution service
    participant D as Durable registry
    participant P as Proposer
    participant E as Evaluator
    O->>D: Label development episode
    O->>S: Evolve using fresh dataset
    S->>D: Read active baseline and dataset
    S->>D: Retrieve labelled development memory
    S->>P: Training examples and baseline only
    P-->>S: Single improved candidate
    S->>E: Frozen candidate, baseline, holdout
    E-->>S: Paired metrics and gate decision
    S->>D: Commit candidate, trial and audit
    S-->>O: Evaluation report
    alt Passing trial and explicit approval
      O->>D: Promote candidate with expected active ID
      D->>D: Check trial and atomically change active pointer
    else Failed gate or rejected approval
      O->>D: No promotion
      Note over D: Existing active version unchanged
    end
```

### Data isolation and experience distillation

The dataset curator registers training and holdout collections. Exact task fingerprints are SHA-256 hashes of canonical task JSON. Registration rejects duplicate instances, train/holdout overlap, reuse of previous protected tasks, and holdout overlap with already labelled episodes. Holdout requires multiple groups and examples with an expected null answer.

The evolution service loads up to eight recent labelled episodes, merges non-duplicate development examples into the curated training set, and gives precedence to curated labels. The optional LLM proposer receives development failure examples and bounded labelled memory, not holdout examples. The deterministic search learns from the merged examples as well.

| Memory record | Stored information | Use |
|---|---|---|
| Episode | Task, answer, execution trace, skill ID, timestamp | Versioned execution evidence |
| Label | Expected outcome and labelled flag | Immutable supervised feedback |
| Skill | Declarative body, parent version and origin | Procedural memory |
| Dataset | Training/holdout examples and holdout digest | Evaluation protocol |
| Trial | Baseline, candidate, dataset and aggregate scores | Deployment evidence |

This is structured episodic and procedural memory, not vector retrieval or automatic semantic consolidation. Exact fingerprints cannot detect paraphrases or semantic contamination. Holdout single-use is enforced for committed trial reports; independent evaluation governance is still necessary.

### Candidate selection algorithm and complexity

The finite search enumerates 15 nonempty separator subsets, 8 combinations of the three Boolean normalization options and 3 duplicate policies: 15 × 8 × 3 = 360 configurations. Selection compares exact-match count first and false-positive count second. A candidate must strictly increase training correct count over the baseline before holdout evaluation.

```text
baseline_metrics = score(active_skill, development_examples)
best = active_skill
for candidate in finite_search_space:
    metrics = score(candidate, development_examples)
    if (correct, -false_positives) improves over best:
        best = candidate
if best.correct <= baseline.correct:
    stop without holdout evaluation
evaluate one selected candidate on fresh holdout
persist candidate and report
```

The optional model proposal replaces enumeration with one structured JSON candidate and the same training-improvement requirement. No weight update or reinforcement-learning policy training occurs. Approximate search work scales as O(360 × N × L), where N is development example count and L is typical task text length (line scanning and a fixed-size separator set). Holdout comparison is O(H × L) for H examples, with an additional paired regression pass. These are algorithmic estimates, not measured latency.

### Evaluation mathematics and release criteria

For each example i, correct(i) = 1 if the returned value exactly matches its expected value (including null for abstention), otherwise 0.

| Metric | Definition | Gate |
|---|---|---|
| Accuracy | Correct predictions / total examples | Candidate minus baseline >= 0.05 |
| Abstention false positives | Expected null but predicted non-null | Candidate count <= baseline count |
| Slice correctness | Correct count within each registered group | No group loses correct cases in aggregate |
| Paired regressions | Baseline correct and candidate wrong on same case | Zero |
| Protected evaluation | One committed trial per dataset | Fresh dataset and matching active baseline |

A candidate may pass training but fail protected evaluation. The failed trial is retained for audit but cannot authorize promotion. The gates are conjunctive, not a weighted average, so improvement on one slice cannot compensate for regression on another. For illustration, 8/16 baseline correct and 12/16 candidate correct is a 25-point gain; promotion still fails if one previously correct example regresses. The example is hypothetical, not a measured benchmark.

### Skill lifecycle, deployment and rollback

```mermaid
stateDiagram-v2
    [*] --> Proposed: training selection
    Proposed --> Rejected: holdout gate fails
    Proposed --> Eligible: holdout gate passes
    Eligible --> Active: operator approves and CAS succeeds
    Eligible --> Stale: baseline changes
    Active --> PreviouslyActive: newer version promoted
    PreviouslyActive --> Active: authorized rollback
    Rejected --> [*]
    Stale --> [*]
```

These are conceptual lifecycle stages derived from trial records and the active pointer, not a persisted status column. A candidate is created in the same transaction as its trial. Promotion requires a passing trial against the exact expected active version; the transaction then changes the active pointer and appends deployment and audit records. Rollback can restore a version that was active in a prior deployment, including the original bootstrap after a first promotion. Historical skill bodies and trial evidence remain unchanged. Serving requests already executing retain their pinned versions.

### Physical storage model and transaction boundaries

```mermaid
erDiagram
    SKILLS ||--o{ SKILLS : parent
    SKILLS ||--o{ ACTIVE : points_to
    SKILLS ||--o{ EPISODES : executed_with
    SKILLS ||--o{ TRIALS : baseline
    SKILLS ||--o{ TRIALS : candidate
    DATASETS ||--o{ TRIALS : evaluates
    SKILLS ||--o{ DEPLOYMENTS : deployed
    SKILLS {
        text id PK
        text tenant
        text parent FK
        text body
        text origin
    }
    ACTIVE {
        text tenant PK
        text skill_id FK
    }
    DATASETS {
        text id PK
        text tenant
        text body
        text digest
    }
    TRIALS {
        text id PK
        text tenant
        text base FK
        text candidate FK
        text dataset FK
        text report
        int passed
    }
    EPISODES {
        text id PK
        text tenant
        text skill FK
        text task
        text answer
        text trace
        text expected
        int labelled
    }
    DEPLOYMENTS {
        text id PK
        text tenant
        text skill FK
        text previous FK
        text kind
    }
    AUDIT {
        int seq PK
        text tenant
        text kind
        text body
    }
```

SQLite WAL is a deliberate single-node design. Connections enable foreign keys and busy timeouts. Write operations use BEGIN IMMEDIATE to serialize registry mutations. Uniqueness on (tenant, dataset) prevents duplicate committed trials. The candidate and trial commit atomically with the audit event. The active pointer is compared against the baseline during trial commit and again during promotion, so stale trials cannot overwrite a different current version. The stored data and roles are logical boundaries inside one trusted process.

### Failure handling and operational design

| Scenario | Current behavior | Trade-off |
|---|---|---|
| No training improvement | Reject without holdout evaluation | No candidate persisted |
| Model output invalid / provider unavailable | Request fails; no promotion | Operator can retry; no durable background job |
| Holdout regression | Persist failed trial and candidate | Holdout consumed; use fresh evaluation data |
| Two concurrent trials | Unique dataset constraint and active check | Duplicate computation possible before commit |
| Active version changes during evaluation | Reject stale trial commit | Re-evaluate on a fresh valid dataset as needed |
| Unauthorized promotion | Role and passing-trial checks | Static credentials require protected management |
| Serving while promotion occurs | Continue using pinned version | Next request reads new pointer |
| Quality degrades after release | Operator restores prior deployed version | No automatic canary or drift detector |
| Database contention | Bounded SQLite busy timeout | Single-node write bottleneck |

### Deployment and scale-out blueprint

The implemented Docker reference runs one FastAPI process with a persistent SQLite volume. This minimizes moving parts and makes the full experiment reproducible. For larger enterprise workloads the following are proposed, not yet implemented:

| Layer | Scale-out design | Why |
|---|---|---|
| Serving | Stateless API replicas, pooled PostgreSQL connections | Horizontal availability and concurrent writes |
| Evolution scheduling | Durable background job queue and bounded workers | Isolate slow candidate searches and provider calls |
| Evaluation service | Separate protected corpus store and evaluator identity | Stronger holdout isolation and auditability |
| Memory | Tenant-scoped retrieval, redaction and semantic deduplication | Higher-quality development evidence |
| Deployment | Shadow evaluation, canary cohorts, automatic rollback triggers | Validate changes on real traffic |
| Skill abstraction | Domain-specific executor and typed tool policies | Extend beyond extraction without arbitrary code execution |
| Observability | OpenTelemetry traces, quality dashboards, provider cost accounting | Track serving and learning separately |
| Security | OIDC, independent reviewer approval, quotas and retention | Production governance and privacy |

The architecture prioritizes reproducible learning and explicit deployment control. A generalized self-evolving agent system should preserve these boundaries even when the skill space expands to workflows, planning strategies or tool selection.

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
