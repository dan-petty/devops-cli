# Design

## Decisions
- Group `logfire`, `logfire-sdk`, and `/^opentelemetry-/` in `.github/renovate.json` (`groupName: "opentelemetry"`) so upstream caps between `logfire` and `opentelemetry` never block unrelated Python updates in the shared `python-dependencies` group.
- Set `"ignoreUnstable": false` on `opentelemetry-semantic-conventions` and `opentelemetry-instrumentation-httpx`, which publish `0.x` beta tags (`0.66b3`, `0.67b0`, `0.67b1`) paired with `opentelemetry` `1.x` releases (`1.45.3`, `1.46.0`, `1.46.1`), so compatible `0.x` beta bumps are not left behind when `1.x` updates.
- Skip only the exact conflicting releases (`"!=1.46.0, !=1.46.1"` for `opentelemetry-api`, `opentelemetry-sdk`, and `opentelemetry-exporter-otlp-proto-common`; `"!=0.67b0, !=0.67b1"` for `opentelemetry-semantic-conventions` and `opentelemetry-instrumentation-httpx`) so later releases (`1.46.2`+ and `0.67b2`+) automatically become candidates once `logfire` lifts its `<1.46.0` / `<0.67b0` cap.

## Rejected alternatives
- Pin range caps `<1.46.0` and `<0.67b0` on `opentelemetry-*`. Rejected per `openspec/specs/renovate-service/spec.md`: a range cap blocks all future releases (`1.46.2`+, `0.67b2`+) until a person edits `.github/renovate.json` again, whereas exact `!=<version>` exclusions self-retry on the next release.
- Downgrade or hold `logfire` at `6.1.0` instead of skipping `opentelemetry` `1.46.x`. Rejected because `logfire-sdk` `6.1.0` also caps `opentelemetry-sdk<1.46.0` and `opentelemetry-semantic-conventions<0.67b0`, so holding `logfire` does not unblock `opentelemetry` `1.46.1` and would only delay safe `logfire` updates.
