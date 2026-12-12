# Design

## Decisions
- Hold the pull request, not the version. `allowedVersions` lists a fact that the resolver knows already. With `status-success` the resolver decides, and the held branch becomes a pull request on its own run after the chain resolves, so a pin does not stay old after a cap lifts.
- Scope the rule to `matchManagers: ["pep621"]`. Docker, Kubernetes, npm and action updates keep `prCreation: immediate`.
- `statusCheckWhen.artifactError: "always"` is a file option and `internalChecksAsSuccess` sits in the rule: without a green `renovate/artifacts` and without counting it, a branch with no other status stays pending and Renovate never opens the pull request.
- Keep the groups (`pydantic-ai`, `opentelemetry`) so coupled packages move in one branch. Keep `ignoreUnstable: false` for the `0.x` OpenTelemetry betas.

## Rejected alternatives
- A range cap `<4.2.6`. It stays after the upstream cap lifts, so a release with a security fix never opens a pull request until a person edits the file. The earlier design of `2026-12-06-8841-skip-pydantic-ai-2-79` rejected it for that reason.
- Keep the `!=` list. It needs one more clause for each release and a person to notice.
- A script that writes `allowedVersions` from the caps. It repeats the work of `uv lock`, and adds code that edits a config that people also edit.
- `prCreation: "not-pending"`. It opens the pull request when the status is red, which is the case to avoid.
