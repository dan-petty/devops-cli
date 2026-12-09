# Proposal: The specs name only commands that run

## Why

Issue #9242. The docs check resolves the commands of the step lines of the scenarios (#9189), and it left the requirement text, the headings and the purpose of each spec unread. A resolver run on those lines gave **41 findings in 22 specs**: a requirement that names a removed or renamed command, and a requirement that describes an option that the command no longer has. A requirement is the contract of the code, so a stale line misleads a person and an agent that reads the spec. The 11 specs of `roadmap-stage` also kept requirements of the removed options `--plan`, `--dry-run`, `--filter`, `--limit`, `--item` and `--why` of `devops roadmap stage`.

## What Changes

- The docs check reads all lines of `openspec/specs/**/spec.md`, and not only the step lines. The mark `*(example)*` after a code span still skips the span. A test covers the purpose, a heading and a requirement line.
- Each of the 41 findings is decided: 25 marked, 15 corrected and 1 removed. A command that a requirement names on purpose as removed or refused has the mark `*(example)*`. A renamed command is corrected, in the requirement and in the scenarios that name the same command. A requirement that describes behavior that no code has is removed.
- The 11 specs of `roadmap-stage` are audited against `devops roadmap stage --help` and the code. Lines that name the removed options now name the setting or the function that does the work (`roadmap.stage.filter`, `roadmap.stage.limit`, `roadmap.stage.jobs`, `--job-item`).
- Four requirements are removed because no code has the behavior: "The job probes a claimed missing check in a helper of its call site" and "The job searches the base tree for a claimed missing check" (`roadmap-stage/premise`), "The plan lists the items that matched no filter when asked" (`roadmap-stage/selection`) and "A paginated devops gh api read of a REST GET counts each page" (`github-api-metrics`, the page walk went with #7818). The delta specs hold the removals, and the spec files already hold the result.
- The requirement "A false absence or a claimed missing check returns the item" of `roadmap-stage/returns` becomes "A false absence returns the item": its second sentence and its scenario named the call-site probe that no code has.
- The requirement "A command of a scenario step line must run" of `docs-command-lines` becomes "A command of a spec line must run".
- Two lines of `roadmap-retitle` that name the removed `devops roadmap retitle` are marked. #9251 removes the requirement of the dead comment.

## Capabilities

- Modified: `docs-command-lines`, `roadmap-stage/premise`, `roadmap-stage/selection`, `github-api-metrics`, `roadmap-stage/returns`, and the wording of 27 more specs.

## Impact

`devops docs check` fails when a spec names a command that the tree does not take. No product code changes.

## Feasibility

On main at 633d71b43, the resolver run on the non-step lines of `openspec/specs` printed 41 findings in 22 specs. `uv run devops roadmap stage --help` lists `--repo`, `--source`, `--job-item`, `--confirm`, `--phase` and `--work`. After the change `uv run devops docs check` exits 0 and `uv run devops openspec validate --all` has no error.

## Existing Tool Considered

Reuse `collect_markdown_argv_references` and `resolve_devops_argv` of the docs check, as #9189 did. No outside tool resolves a command against the Typer tree. The change adds no module.
