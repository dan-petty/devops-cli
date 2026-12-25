# Proposal: #11445

## Why

The `alternatives` job read the ADRs of a repository with one GitHub request for each file (#11445). dan-petty/devops-cli has 82 files in `docs/adr/`, so each read sent 83 requests. The prepare phase of each unit and the `alternatives` row of the sweep both read them, together about 575 requests in one hour.

All jobs of the Service share one window of 4,000 requests in one hour. The window is full in most hours, and each job then waits. A sweep that waits too long ends at its deadline of 600 seconds, and the rows after that point do not run.

## What Changes

- The store of the roadmap jobs has a new read, `repository_file_texts`: the text of each file directly in a directory of the default branch, from one GraphQL request.
- `read_adrs` uses it. The selection of the ADRs, their order and the warnings do not change.
- The dry run of `devops roadmap alternatives` lists this one request.

## Capabilities

### Modified Capabilities

- `roadmap-alternatives/adr`: how the check reads the ADRs of the repository.

## Impact

- Source: `src/devops_cli/roadmap/adr.py`, `src/devops_cli/roadmap/stores/github_store.py`, `src/devops_cli/roadmap/stores/store.py`, `src/devops_cli/roadmap/alternatives_eval.py`, `src/devops_cli/roadmap/request_plan.py` and the messages of the dry run.
- Measured on dan-petty/devops-cli on 2026-12-25: 1 request in place of 83. The 82 texts are equal to the files in git.
- The request counts in the GraphQL limit of GitHub with a cost of 1 point, not in the REST limit.
- No setting, metric, prompt or manifest changes.
- After the release, the requests of the row `alternatives` in one hour go on #11445.

## Feasibility

**Premise verdict:** holds

- `test_all_adrs_come_from_one_read` fails on the base: the base reads each file on its own.

## Existing Tool Considered

GitHub GraphQL gives a directory with the text of its files in one query, and the store already sends GraphQL queries. The change adds no dependency. Cost to build: about 15,000 tokens.
