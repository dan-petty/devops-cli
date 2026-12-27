# Proposal

## Why

The help of `devops roadmap explain` says that its reasons are the texts of the "Left out" list of `stage --plan` (#11856). `devops roadmap stage` has no option `--plan`, so a reader who runs it gets a usage error. The spec of the command names the same option.

## What Changes

- The help names what prints the list: `implement --plan` and the report of a stage Job.
- The requirement of the command says the same.
- No behavior changes. The two command documents are made again from the help.
- Fits one pull request.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `roadmap-explain`: the first requirement names the report of a stage Job in place of `stage --plan`.

## Impact

- Code: one help text in `src/devops_cli/lang/en/help.py`.
- Documents: `docs/CLI_REFERENCE.md` and `docs/commands/roadmap.md`, both generated.
- No new library, option, setting, manifest or dependency.

## Feasibility

**Premise verdict:** holds

On 74c5665dd `devops roadmap stage --plan` exits 2 with "No such option". `stage_cmd` of `src/devops_cli/commands/roadmap_jobs.py` prints the report with `render_stage_plan`, which holds the "Left out" list.

## Existing Tool Considered

`devops docs generate` makes both documents from the help text, so the change edits no generated file by hand.
