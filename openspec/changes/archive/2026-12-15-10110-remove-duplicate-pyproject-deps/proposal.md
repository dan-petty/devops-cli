# Proposal: Remove parent-resolved duplicate dependencies from pyproject.toml

## Why
`pyproject.toml` pins 19 companion/child packages whose versions are already resolved and constrained by another direct dependency (such as `tenacity` capped `<9.2.0` by `google-genai`, `opentelemetry-*` capped by `logfire`, `pydantic-core` exact-pinned by `pydantic`, `httpcore2` exact-pinned by `httpx2`, and `botocore` bounded by `boto3`), causing Renovate `uv lock` failures (`renovate/tenacity-9.x` stuck for 68 days) and duplicate dependency churn (`#10110`).

## What Changes
- Remove 19 parent-resolved duplicate pins from `pyproject.toml`, upgrade `"logfire==6.2.0"` to `"logfire[httpx]==6.2.0"` so `logfire` explicitly owns `opentelemetry-instrumentation-httpx`, remove `"openai"` from `deptry` `DEP002`, and document the intentionally parent-owned direct imports in `[tool.deptry.per_rule_ignores].DEP003`.
- Re-lock `uv.lock` with `uv lock` (runtime resolved package set remains identical).
- `skip_specs: true`: dependency manifest hygiene that preserves all runtime behavior.

This change fits one pull request.

## Feasibility
Confirmed against `uv.lock`, installed package metadata, `uv lock --check`, and `deptry src`.

## Existing Tool Considered
Uses `uv` dependency resolution and `deptry` `DEP003` configuration directly. No internal code is deleted.
