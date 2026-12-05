# Operations and validation

## Local and Docker
Use a fresh database for the demo. Set EVO_DB to a writable absolute path for local use. Docker mounts a named volume at /data; do not mount a network filesystem that does not support SQLite locking. Back up via SQLite backup API or a coordinated database snapshot including WAL.

## Verification
Run pytest -q and python examples/demo.py on an isolated database. CI compiles Python, executes tests, runs the demonstration and builds the Docker image. Model-assisted proposal requires independent provider compatibility tests and a secret; CI uses deterministic search.

## Monitoring
GET /v1/metrics provides per-tenant counts for skills, labelled episodes, trials, passed trials and deployments. GET /v1/audit provides paginated state changes with monotonically increasing sequence IDs. No Prometheus/OTLP exporter is included. Monitor database disk growth, request latency, failure rates, model spend and quality on fresh evaluation samples.

## Incident response
If a promoted skill degrades live quality, look up active and previous versions using the registry and audit log, then roll back using the expected-active version. A rollback is a new audit/deployment record, not deletion of history. The prior version becomes active immediately for subsequent requests.

## Limits
No online traffic canary controller, distributed training, arbitrary code generation or model-weight learning. Static API role secrets and single-node SQLite are reference deployment choices. Production rollout requires load, security, backup/restore, domain-quality and independent holdout validation.
