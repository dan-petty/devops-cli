# Proposal: #7295

## Why
When `resolve_environment` loads an environment tree from an `infra.repos` checkout, it performs no local freshness check. Reads and cluster-writing commands silently consume stale, dirty, or misconfigured (`core.bare=true`) checkouts, applying outdated manifests or config without warning or refusing.

## What Changes
- Extend `EnvironmentTree` with `checkout: Path | None = None` and `branch: str | None = None` and record both when `resolve_environment` selects an `infra.repos` checkout.
- Add `write: bool = False` to `resolve_environment` and `load_cluster_secrets_table`.
- Inspect `infra.repos` checkouts using local git commands via `run_subprocess(..., local_read=True)` with zero network calls (`config --get core.bare`, `branch --show-current`, `rev-parse --abbrev-ref --symbolic-full-name @{upstream}`, `rev-list --left-right --count HEAD...@{upstream}`, `status --porcelain`):
  - On `write=False` (reads, dry runs, and plans), warn on stderr naming the checkout, branch, counts, and exact repair command (`git -C <checkout> config core.bare false`, `git -C <checkout> pull --ff-only`, `git -C <checkout> stash --include-untracked`).
  - On `write=True` (mutating cluster commands), raise `ConfigurationError(..., key="infra.repos")` with the same diagnostic and repair command.
- Pass `write=not (dry_run or is_dry_run())` (and `not plan` where applicable) in `devops argo cd apps bootstrap-gitops`, `devops k8s deploy-stack`, `devops k8s teardown-stack`, `devops k8s bootstrap`, `devops k8s ollama prune`, `devops k8s push-secrets`, `devops k8s bootstrap-mattermost --push-secrets`, and `devops grafana dashboards sync`.

## Capabilities
- Extends `k8s-environment-root` with checkout and branch provenance, read warnings, and write refusals on stale, dirty, or bare checkouts.

## Impact
- Prevents stale or dirty `infra.repos` checkouts from reaching the cluster while keeping reads, dry runs, and plans non-blocking with actionable stderr warnings.

## Feasibility
Confirmed in `src/devops_cli/k8s/environment.py`, `src/devops_cli/k8s/cluster_secrets.py`, `src/devops_cli/lang/en/errors.py`, `src/devops_cli/output/console.py`, and all seven writing commands.

## Existing Tool Considered
GitPython covers git reads, but `src/` removes GitPython to keep all git invocations behind the `run_subprocess` seam enforced by invariant tests. Local git reads with `local_read=True` add only the `infra.repos` policy, messages, and command flags.
