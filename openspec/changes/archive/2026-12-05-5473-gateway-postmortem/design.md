# Design

## Decisions
- Record the postmortem at `docs/postmortems/2026-11-05-litellm-gateway-failures.md` with the 8 required SRE outline sections in order (`Summary`, `Impact`, `Timeline`, `Root Cause`, `Trigger`, `Detection`, `Resolution`, `Action Items`) and T10 column schemas.
- Label the 28-day SLO window query (pinned `start=` and `end=`) separately from the `#4709` 30-day dashboard window (`124 %`).
- Explicitly mark root cause and trigger as not determinable from retained telemetry due to 30-day Prometheus (`retention: 30d`) and Loki (`retention_period: 720h`) expiration, linking `#8624` rather than fabricating a model group or error class.
- Add `"docs/postmortems/*.md"` to `.nav.yml` and link from `README.md`.

## Rejected alternatives
- Comment-only postmortem on the issue: rejected because no pull request delivers it.
- Inferring a root cause without retained error logs or daily splits: rejected under factual accuracy and SRE rules.
