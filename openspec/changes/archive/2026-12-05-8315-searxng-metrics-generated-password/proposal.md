# Proposal: #8315

## Why

After `dan-petty/homelab#898` merged, `research/searxng-metrics-auth` declares a 32-byte hex generator for `password` (`searxng_metrics_password`). `docs/CLUSTER.md`, `k8s/README.md`, and `openspec/specs/stack-credential-sync/spec.md` still state that a person types `searxng_metrics_password` and that the Secret is optional on push, while `tests/invariants/test_k8s_searxng.py` asserts literal fixture copy values rather than project code.

## What Changes

- Update `docs/CLUSTER.md` to state that `devops k8s push-secrets --stack research` generates both `SEARXNG_SECRET` and `searxng_metrics_password`, prints neither value, and always creates Secret `research/searxng-metrics-auth`, keeping the optional pod reference (#6805).
- Update `k8s/README.md` to state that `research/searxng-metrics-auth` reads keyring `searxng_metrics_password` and generates the password when the keyring and live Secret have none.
- Update the `stack-credential-sync` spec requirement for `research/searxng-metrics-auth` and 32-byte hex password generation, replacing the old `devops/searxng-metrics-auth` warning wording.
- Delete `tests/invariants/test_k8s_searxng.py` (and remove it from `docs/TESTING.md`).

## Capabilities

- `stack-credential-sync`: modifies the SearXNG metrics Secret row requirement.

## Impact

- Docs & specs: `docs/CLUSTER.md`, `k8s/README.md`, `docs/TESTING.md`, `openspec/specs/stack-credential-sync/spec.md`.
- Tests removed: `tests/invariants/test_k8s_searxng.py`.

## Feasibility

- Confirmed in `docs/CLUSTER.md:260`, `k8s/README.md:309`, `openspec/specs/stack-credential-sync/spec.md:207`, and `tests/invariants/test_k8s_searxng.py`.

## Existing Tool Considered

No open tool covers repository documentation corrections or fixture-copy test removal (`alternatives` check verdict: `not-applicable`). Verification uses `git grep`, `openspec validate --strict`, `rumdl`, `docs check`, and `pytest`.
