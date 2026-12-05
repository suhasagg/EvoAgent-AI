# Security model

Skills are declarative Pydantic objects with a finite search space, not Python, shell or generated regular expressions. The execution engine cannot access external tools or mutate external systems. Untrusted task text is treated as input data. LLM output must pass strict schema validation and the same objective evaluation as search-generated candidates.

Tenant identity and runner/operator roles are mapped from server-configured bearer secrets. Runner credentials cannot label, evolve or promote. The tenant scopes every public query. Promotion and rollback require explicit operator actions and compare-and-swap version checks.

Development memory may contain sensitive data. The optional external model receives bounded development failures and labelled examples; configure a permitted provider or keep search mode. Do not use real customer data in the public demo. Use TLS, identity proxy, secret management, ingress rate limits, retention/deletion and encrypted backups in deployment. SQLite files and the local CLI are trusted operator resources.

Holdout overlap checks detect exact instances, not paraphrases or semantic leakage. One committed trial per protected dataset prevents iterative tuning against the same report through the API, but curators can undermine isolation by manually leaking labels. Use genuinely independent private evaluation corpora and a separate evaluator service for higher assurance.

This is not autonomous self-modifying code, weight training, a security sandbox or a general-purpose AI agent. It is a bounded skill-evolution platform with enforceable promotion gates.
