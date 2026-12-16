# Proposal: #10321

## Why

A plan can copy an invented shape of the output of a tool into its tests, so the tests pass and the fix does nothing (#10321). Plan pull request #10298 read Kilo token counts from a field that the real tool does not print.

## What Changes

- The stage prompt tells the writer to give a `Sample source:` line, with a capture command or a schema link, when the plan parses the output of a tool that the repository does not own.
- `publish` refuses a `Sample source:` line that gives neither, such as a test of the repository.
- `publish` refuses a plan whose paragraph parses the JSON output of an outside command with no `Sample source:` line.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/phases`: the check of the sample of outside output.

## Impact

- `src/devops_cli/roadmap/stage/stage_plan_checks.py` and `stage_job_phases.py`, `src/devops_cli/ai/tasks/roadmap_stage_coder.md`, `src/devops_cli/lang/en/messages.py`.
- No dependency, setting, command or manifest.

This change fits one pull request.

## Feasibility

- The premise is confirmed. The fixture of the Kilo event at line 99 of `tests/roadmap/stage/test_roadmap_stage_engine_kilo.py` on `origin/main` holds a top-level `tokens` field, which #10321 reports that the real tool does not print.
- The test fixture is lines of the first head of plan pull request #10298. The test fails on the base: the plan is staged.

## Existing Tool Considered

No open tool judges where a sample in a plan comes from. The check is a few regular expressions on the plan text. Cost to build: about 20,000 tokens and 30 minutes. No internal code is deleted.
