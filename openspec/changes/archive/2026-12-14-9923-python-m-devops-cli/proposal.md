# Proposal: #9923

## Why

The scheduled project review never succeeds (#9923). `devops roadmap review due --run` starts `sys.executable -m devops_cli roadmap review run ...` for each due week (`src/devops_cli/roadmap/project_review/due.py`). The package has no `__main__.py`, so Python refuses the start, and the step raises `RoadmapReviewError`. The `project-review` CronWorkflow runs each hour and shows 0 successful and 80 failed runs since #9412.

## What Changes

- `_run_review_subprocess` starts the review child as the other devops children do: `sys.executable -P -m CONST_DEVOPS_CLI_ENTRY_MODULE`. `CONST_DEVOPS_CLI_ENTRY_MODULE` is `devops_cli.entry`. The four other starts of devops in `src` use the same argv: `commands/telemetry.py`, `ai/mcp/dispatcher.py`, `ai/agent_audit/filing.py` and `github/onboard/service_rows.py`.
- `-P` keeps the working folder of the child off `sys.path`. That folder is a clone of the reviewed repository, so no module in the clone takes the place of a dependency.
- The knowledge base page of uv names `uv run python -P -m devops_cli.entry --help`. The old line, `python -m devops_cli.main --help`, printed nothing, because `main.py` has no `__main__` block.

## Capabilities

- Modified: `roadmap-project-review-schedule` (new requirement: the start of the review child).

## Impact

- The hourly `project-review` run can run the review of each due week again.
- No setting, command or output changes.
- The change is one function, one test and one documentation line, so it fits one pull request.

## Feasibility

- With Python 3.15.2, `python -m devops_cli roadmap review run --help` exits 1 with `No module named devops_cli.__main__` (checked on 2026-12-14 in a checkout).
- The cluster run `project-review-1797250020` failed in step `run-due` with the same message for `dan-petty/danielpetty.com` (2026-W46). The CronWorkflow status shows `succeeded=0`, `failed=80`.
- In a folder with a `typer.py` that exits on import: `python -m devops_cli.entry roadmap review run --help` imported that file, and `python -P -m devops_cli.entry roadmap review run --help` printed the help and exited 0.

## Existing Tool Considered

Python's `-P` option (3.11+) and `python -m` of the existing entry module, as the project already does in four places. No tool to add, and the change deletes no internal code.
