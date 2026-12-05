# Proposal: #5473

## Why
SLO 3 of the LLM gateway (`LlmGatewayRequests`, 99.5 % objective, `#4709`) consumed 124 % of its 30-day dashboard error budget across `2026-10-24` to `2026-11-05` (`99.38 %`, `n = 129,417`, peak day `346`), exceeding the 20 % postmortem threshold of `docs/guidelines/sre.md` with no recorded incident or postmortem.

## What Changes
- Add the postmortem `docs/postmortems/2026-11-05-litellm-gateway-failures.md` in the SRE outline with T10 tables, pinned Prometheus/Loki queries, recorded impact figures, explicit documentation of the aged-out 30-day retention data gap, and action item `#8624`.
- Include `"docs/postmortems/*.md"` in `.nav.yml` for the strict docs site build and link the postmortem from `README.md`.

## Capabilities

### New Capabilities
- `monitoring-postmortems`: Versioned postmortem documents under `docs/postmortems/` included in docs site navigation and following SRE/T10 rules.

## Impact
- `docs/postmortems/2026-11-05-litellm-gateway-failures.md`
- `.nav.yml`
- `README.md`

## Feasibility
Confirmed against `docs/guidelines/sre.md`, `k8s/devops/monitoring/slos/llm-gateway-requests.yaml`, `dan-petty/homelab` retention configs (`30d` Prometheus, `720h` Loki), `#8624`, and `uv run devops prometheus query` returning `No results.` for the aged-out window.

## Existing Tool Considered
Used Prometheus, Loki, and the Google SRE postmortem outline (`docs/guidelines/sre.md`, T10 in `docs/DESIGN.md`); no new tool or code built.
