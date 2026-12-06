# Proposal: #8844

## Why
Issue #8844 reports that the Renovate Python minor batch updates `opentelemetry-api`, `opentelemetry-sdk`, and `opentelemetry-exporter-otlp-proto-common` to `1.46.1` alongside unrelated packages (`genai-prices`, `httpcore2`, `httpx2`, `logfire`, `openai`, `ty`), and fails `uv lock` with exit code `1`. `opentelemetry-sdk` `1.46.1` requires `opentelemetry-semantic-conventions==0.67b1`, while `logfire` `6.2.0` (`logfire-sdk==6.2.0`) caps `opentelemetry-api<1.46.0`, `opentelemetry-sdk<1.46.0`, `opentelemetry-semantic-conventions<0.67b0`, and `opentelemetry-instrumentation<0.67b0`.

Because `logfire` and `opentelemetry-*` are not grouped in `.github/renovate.json`, `opentelemetry-semantic-conventions` and `opentelemetry-instrumentation-httpx` skip `0.67b1` under Renovate's unstable filter, and `opentelemetry` `1.46.0` and `1.46.1` are not excluded, the failing `opentelemetry` bump blocks all six compatible Python updates. The Dependency Dashboard (#6030) shows no other fault for these packages.

## What Changes
- `.github/renovate.json` groups `logfire`, `logfire-sdk`, and `/^opentelemetry-/` in `groupName: "opentelemetry"` so `logfire` and `opentelemetry` releases move together and separately from unrelated Python dependencies.
- `.github/renovate.json` sets `ignoreUnstable: false` and `allowedVersions: "!=0.67b0, !=0.67b1"` for `opentelemetry-semantic-conventions` and `opentelemetry-instrumentation-httpx`, and `allowedVersions: "!=1.46.0, !=1.46.1"` for `opentelemetry-api`, `opentelemetry-sdk`, and `opentelemetry-exporter-otlp-proto-common`.
- `pyproject.toml` and `uv.lock` stay unchanged on `main`.
- Adds a requirement to capability `renovate-service` for grouping `logfire` and `opentelemetry` and allowing `0.x` beta bumps with exact-version skips.

## Capabilities
- Modified: `renovate-service` (one ADDED requirement).

## Impact
Renovate isolates `logfire` and `opentelemetry` from the general Python dependency group, allowing `genai-prices`, `httpcore2`, `httpx2`, `logfire`, `openai`, and `ty` to update cleanly while holding incompatible `opentelemetry` `1.46.0` and `1.46.1` releases. Later releases (`1.46.2`+ / `0.67b2`+) stay eligible automatically once `logfire` lifts its cap.

## Feasibility
- PyPI metadata: `logfire-sdk` `6.2.0` declares `opentelemetry-api<1.46.0`, `opentelemetry-sdk<1.46.0`, `opentelemetry-instrumentation<0.67b0`, and `opentelemetry-semantic-conventions<0.67b0`; `opentelemetry-sdk` `1.46.0` requires `opentelemetry-semantic-conventions==0.67b0`, and `1.46.1` requires `0.67b1`.
- Probe `uv lock` on a temporary copy of `pyproject.toml` and `uv.lock` with `genai-prices==0.3.0`, `httpcore2==2.18.0`, `httpx2==2.18.0`, `logfire==6.2.0`, `openai==3.65.0`, and `ty==1.2.0` (keeping `opentelemetry-*` at `1.45.3` / `0.66b3`) exits `0` and resolves `276` packages.
- Probe `uv lock` with `opentelemetry-semantic-conventions==0.67b1` and `logfire==6.2.0` exits `1` due to `logfire-sdk` `<0.67b0`.
- Renovate `44.239.2` `pep440` `matches`: `!=1.46.0, !=1.46.1` rejects `1.46.0` and `1.46.1` and accepts `1.45.3`, `1.46.2`, and `1.47.0`; `!=0.67b0, !=0.67b1` rejects `0.67b0` and `0.67b1` and accepts `0.66b3`, `0.67b2`, and `0.68b0`.
- `npx --yes --package renovate@44.239.2 -- renovate-config-validator --strict --no-global .github/renovate.json` exits `0`.
- `uv lock --check` exits `0` on `main`.
- Fit: one pull request.

## Existing Tool Considered
Renovate `groupName`, `ignoreUnstable`, and `allowedVersions` with comma-separated `!=<version>` specifiers cover the need with no new code. No internal code exists to delete.
