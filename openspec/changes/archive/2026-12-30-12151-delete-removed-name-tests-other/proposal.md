# Proposal: #12151

## Why

The owner asked on 2026-12-30 to delete the tests that find no fault. The rule is in #12148: a test names a fault of the product that makes it fail. Issue #12151 holds one part of these tests: they look for a deleted name, a copy of a value or a source text. Issues #12149 and #12150 hold the other parts. Such a test passes when the fault comes back under another name, and it fails for a correct change. The specs asked for many of these tests, so a later plan can ask for them again.

## What Changes

- 73 tests go. They looked for the absence of a deleted command, option, module, constant or file, for a constant, an enum or a table that equals its own copy, for the declaration of a metric, for the words of a docstring, or for the source text of a Python file.
- 52 tests change. They lose the part that finds no fault and keep their check of the behavior.
- 13 of these 125 tests are not on the list of #12151. Five of them go: three compared `CONST_ROADMAP_REFINE_RULES_SINCE` with a past date, one compared two job tables with a copy, and one is now a part of the test of the six quality limits. The other eight lose asserts, and `design.md` names them.
- The test of the manifests of the router keeps one assert: the grace of the pod is the grace that the code states. Its other asserts were copies of manifest values, which no test asserts (#6060).
- The test of the labels of the items gauge, which #12149 changed, now compares whole words. The word "repository" passed for the label `repo`.
- The description of the metric `devops_cli_roadmap_row_seconds` no longer holds a copy of the number of rows.
- The constants and the functions that only these tests used go with them.
- The specs lose each requirement and each scenario that asked for such a check. A requirement that also holds behavior stays, with a scenario of that behavior.
- No command, option, message, setting or manifest changes. The change has a spec delta because the specs demanded the checks.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- Only a check of a deleted name, of a source text or of a copy goes: `decision-workflows`, `design-tokens`, `k8s-image-pins`, `project-brain/kb-front-matter`, `roadmap-implement-job/stops`, `roadmap-intake-jev`, `roadmap-state/records`, `roadmap-sweep`, `runner-job-sizes`, `scanner-recording`, `security-scan-surface` and `tf-graph-plan-json`.
- A requirement keeps its behavior under a new name: `command-dry-run-class`, `console-output`, `grafana-dashboard-lint`, `metric-instruments`, `otlp-export`, `repos-onboard/service`, `review-persona-cleanup`, `roadmap-commonmark-parser`, `roadmap-implement-runner`, `roadmap-job-limits`, `roadmap-refine/proposal`, `roadmap-stage-settings`, `scanner-adapters` and `threat-intel-lookup-outcome`.
- A requirement keeps its scenarios and loses the empty part: `ci-test-selection`, `github-app-identity`, `k8s-logs`, `pr-grounding`, `research-judge`, `review-session`, `roadmap-intake-pods`, `roadmap-project-review/row-checks`, `roadmap-resolve`, `roadmap-service-deployment`, `roadmap-stage/selection` and `tf-github-agent-guard`.

## Impact

- Changed: test files under `tests/`, and the specs above.
- Under `src/`, one metric description changes, and three constants go, which no code reads: `CONST_ROADMAP_REFINE_DUE_STAMP`, `GOLDEN_SIGNAL_ORDER` and `SIZE_BUCKETS`.
- Unchanged: the public behavior of devops-cli.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- Two agents read each listed test. The second agent argued against each deletion, and a test that guards a real fault stayed.
- Click refuses each unknown command by itself: `devops scan fix` *(example)* prints `No such command 'fix'` and exits 2. So a test of one deleted command finds no fault.
- An import of a deleted module fails at once, and `mypy --strict src` reports it. So a test of one deleted module finds no fault.
- 5 tests that were on the list stay, because each one finds a fault. `design.md` names them.
- The change of #12149 deletes 26 other tests of the list and trims four more.
- The run of the whole suite in CI and the comparison of the coverage with `main` prove that the deletion lost no check of the source code.

## Existing Tool Considered

pytest, Click, `mypy` and `ruff` cover the need, so the change builds nothing. The hook `docs-check` compares `docs/TELEMETRY.md` with the declared metrics. The change deletes the 73 tests, the empty parts of 52 tests and their unused constants and functions.
