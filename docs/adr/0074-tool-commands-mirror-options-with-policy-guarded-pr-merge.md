---
status: accepted
date: 2026-12-14
decision-makers: [owner]
issue: 9564
tracker: 5223
supersedes: ["0037"]
body-hash: 8460cc61df323f556f8cf4f444e65f419c22de7f1f3d1a2ff9bf3731f1bb88c5
---

# Tool commands mirror options with policy-guarded pr merge

## Context and Problem Statement

[ADR 0037](0037-tool-commands-mirror-and-pass-through-options.md) established the pass-through registry (`REGISTRY`) so commands that run an upstream CLI tool mirror that tool's command names and options while API-based commands take API route names, and it kept `pr merge`, `auth`, `secret set`, `repo delete`, and `release` unexposed. On 2026-11-27 in `dan-petty/homelab#538`, the owner decided that agents merge pull requests in `dan-petty/homelab` after second-agent review. Because `devops pr merge` did not exist, agents bypassed `devops pr` and sent raw `devops gh api graphql` merge mutations without policy, head-commit, or review-evidence checks.

## Decision Drivers

- Keep CLI command and option names aligned with upstream tool documentation so agents and developers do not guess wrapper-specific renames.
- Enforce security, repository scoping, rate-limit pacing, and MCP safety bounds explicitly in one registry rather than scattering ad-hoc guards across subcommands.
- Keep dangerous or out-of-policy operations (`auth`, `secret set`, `repo delete`, `release`) unexposed, and keep `pr merge` out of raw pass-through (`NEVER_WRAPPED`).
- Give agents and people a policy-guarded `devops pr merge` command backed by `gh pr merge --squash --match-head-commit` with an owner-controlled repository allowlist (`pr.merge.agent_repositories`, empty by default), review-comment verification, and checks gating.

## Considered Options

- **Keep `REGISTRY` mirror rules, keep the four never-wrapped verbs (`auth`, `secret set`, `repo delete`, `release`) and raw `pr merge` in `NEVER_WRAPPED`, and expose policy-guarded `devops pr merge`**: chosen.
- **Keep `pr merge` unexposed under ADR 0037**: rejected, because agents merge `dan-petty/homelab` pull requests under the owner decision of 2026-11-27 and raw GraphQL mutations bypass policy and evidence checks.
- **Move `pr merge` into raw pass-through `REGISTRY`**: rejected, because raw pass-through does not enforce `pr.merge.agent_repositories`, required `--match-head-commit`, `--review` comment verification, or the `devops pr checks` gate.
- **Per-command hand-wrapped Typer option subsets across all tools**: rejected, because wrappers drift behind upstream tool releases and produce high usage-error rates on valid tool flags.

## Decision Outcome

Chosen option: "Keep `REGISTRY` mirror rules, keep the four never-wrapped verbs (`auth`, `secret set`, `repo delete`, `release`) and raw `pr merge` in `NEVER_WRAPPED`, and expose policy-guarded `devops pr merge`", because it preserves the mirror rule for pass-through tool and API commands while enforcing the owner's merge policy in one tested command instead of raw GraphQL calls.

- **Pass-through and API mirror rule.** `src/devops_cli/core/passthrough.py` remains the single registry for pass-through tool commands (`devops_paths`, `runner`, `mode`, `owned_options`, `refused_options`, `mcp_allowlist`, `run_cost`, `page_rule`, and `timeout`), and API-based tool commands continue to mirror API route nouns and verbs.
- **Never-wrapped pass-through verbs.** `NEVER_WRAPPED` keeps `pr merge`, `auth`, `secret set`, `repo delete`, and `release` out of raw pass-through.
- **Policy-guarded `devops pr merge` (and `devops gh pr merge`).** The command wraps `gh pr merge <n> --repo <owner/name> --squash --match-head-commit <sha>` (with optional `--auto`) behind explicit guards: `pr.merge.agent_repositories` (empty default, agent callers only), required `--match-head-commit` matched against the live pull request head, `--review <comment URL>` verified on the pull request or a closed issue against the head commit timestamp and full head SHA (required for agent callers, checked when given by a person), and `devops pr checks <n>` passing unless `--auto` is passed.

### Consequences

- Good, because downstream pass-through commands and API routes keep one authoritative mirror contract while agent merges in allowed repositories gain deterministic policy, head, review, and check guards.
- Good, because default settings keep `pr.merge.agent_repositories` empty, refusing agent merges on `dan-petty/devops-cli` and every unconfigured repository before any write.
- Bad, because the `devops gh api` REST route guard still does not inspect GraphQL request bodies, so closing raw GraphQL merge mutations remains a separate follow-up.

### Confirmation

`tests/core/test_passthrough.py`, `tests/commands/test_pr_merge.py`, `tests/commands/test_api_command_names.py`, `tests/invariants/test_adr_records.py`, `tests/invariants/test_adr_superseded_citations.py`, and `uv run devops docs check`.

## More Information

- [Passthrough registry](../../src/devops_cli/core/passthrough.py)
- [Policy-guarded PR merge](../../src/devops_cli/github/pr_merge.py)
- [ADR 0037](0037-tool-commands-mirror-and-pass-through-options.md) (superseded)
- Owner decisions: `#5223` (2026-11-12) and `dan-petty/homelab#538` (2026-11-27); implementation issues `#6597` and `#9564`.

## Status History

- 2026-12-14: Supersedes ADR 0037 to add policy-guarded `devops pr merge` for `#9564` while keeping the pass-through mirror rules and `NEVER_WRAPPED` list.
