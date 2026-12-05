# Architecture and correctness

The serving agent is a small deterministic planner/observer/verifier for bounded key-value extraction. A skill is a typed data object specifying separators, key normalization, value normalization and duplicate handling. It is intentionally not arbitrary executable code. The optional LLM creates candidate skills; the serving agent itself does not require an LLM.

## Learning plane

An operator registers an immutable dataset containing development and protected holdout examples. Exact task fingerprints must be disjoint; earlier protected tasks cannot be reused as development examples or feedback. Registration also requires multiple evaluation slices and abstention cases. The operator must still ensure semantic independence and realistic distributions.

The search proposer enumerates 360 configurations (15 nonempty separator subsets × 8 flag combinations × 3 duplicate policies) and selects a candidate using only development accuracy and false positives. Recent labelled experience is merged into the training pool, with curated data taking precedence and exact duplicates excluded. The alternative model proposer sees only development failures and labelled development episodes, returning one typed skill. Both must improve development accuracy before evaluation.

The held-out evaluator scores a single selected candidate against the same active baseline on identical cases. The gate requires at least five percentage points of absolute improvement, no increase in false positives on abstention examples, and no reduction in correct counts in any slice, and zero regressions on previously correct paired examples. This is an empirical gate, not statistical significance or formal safety proof.

## Registry and concurrency

SQLite WAL provides durable single-node persistence. Each trial commits candidate, immutable evaluation report and audit row in one transaction. A unique tenant/dataset trial constraint makes the holdout single-use for committed reports. Concurrent candidate calculations may duplicate compute but only one result is saved. The active version is checked at commit; stale evaluations cannot be promoted. The operator promotion transaction compares the expected active version and verifies a passing trial against that exact version. Rollback is restricted to previously deployed skills.

Each request pins the active version at read time; a promotion does not change in-flight work. Feedback is immutable and tenant-scoped. No serving episode mutates the active skill automatically.

## Separation of responsibilities

- Runner: execute the active skill, receive result and trajectory ID.
- Operator: label episodes, initiate evolution, inspect aggregate metrics, approve promotion and rollback.
- Dataset curator: trusted local CLI/database access. Holdout labels are not exposed through HTTP.
- Model provider: optional external proposer with no tool permissions or registry write access.

The trusted process can see all data; this is logical isolation, not a separate evaluator security service. A malicious operator with database access can defeat the experimental protocol.

## Scale path

This release uses a local SQLite volume and one HTTP process. Move to PostgreSQL, partition tenant data, use durable background jobs, enforce quotas, and separate evaluator credentials before multi-node rollout. HTTP evolution is synchronous and bounded by finite search or one model request. No distributed worker or exactly-once network guarantee is claimed.
