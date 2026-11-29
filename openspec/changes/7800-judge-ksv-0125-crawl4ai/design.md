# Design

## Decisions
Scope the `KSV-0125` exception strictly to `k8s/devops/crawl4ai/deployment.yaml` for 3 days (`expired_at: 2026-12-02`) under `misconfigurations:` in `.trivyignore.yaml`, linking tracking issue `#7800`.

## Rejected alternatives
- Mirroring `unclecode/crawl4ai` into a separate private registry requires cluster infrastructure and image-sync setup outside this bugfix issue.
- Globally ignoring `KSV-0125` across all paths hides real untrusted registry misconfigurations.
