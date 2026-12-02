# Proposal: #8043

## Why
The alternatives check of #8002 gave the verdict `none` and stated that joblib reads only the CPU count or affinity, when `loky.cpu_count()` (`loky` 3.7.0, used by joblib) reads the cgroup v1 and v2 CPU quota and CPU affinity. The check prompt had no rule requiring a `fetch_page` read of a candidate's source or documentation before making a `lacks` claim, and `validate_reply` accepted unverified `lacks` claims without checking `tools.pages.fetched`.

## What Changes
- Require a `fetch_page` read of the candidate's source or documentation cited in `sources` before a `covers` or `partly` reply writes `lacks` in `src/devops_cli/ai/tasks/roadmap_alternatives.md`.
- Drop `lacks` items in `validate_reply` for `covers` and `partly` replies when no URL in `reply.sources` matches a fetched page in `tools.pages.fetched`, and record an unverified-function line in the alternatives block of the issue body.
- Add offline regression tests in `tests/roadmap/test_roadmap_alternatives.py`.

## Capabilities
- `roadmap-alternatives-lacks`: Require a cited `fetch_page` read before accepting `lacks` claims on `covers` or `partly` verdicts.

## Impact
- `src/devops_cli/ai/tasks/roadmap_alternatives.md`
- `src/devops_cli/lang/en/messages.py`
- `src/devops_cli/roadmap/alternatives.py`
- `tests/roadmap/test_roadmap_alternatives.py`

## Feasibility
Confirmed against source: `src/devops_cli/k8s/workers.py:18` and `pyproject.toml:95` use `loky.cpu_count()`, `src/devops_cli/ai/tasks/roadmap_alternatives.md:38` has no `fetch_page` prerequisite on `lacks`, and `src/devops_cli/roadmap/alternatives.py:1388` writes `_clean(reply.lacks, allowed)` without verifying `tools.pages.fetched`. Live evaluation set work is deferred to #8051.

## Existing Tool Considered
`loky` 3.7.0 (`loky.cpu_count()`) covers cgroup v1/v2 CPU-quota reading and is already in use at `src/devops_cli/k8s/workers.py:18`. No open tool implements this repository's prompt rule or reply validation on `lacks`, so this change implements the check in internal code (under 100 lines plus tests).
