# Proposal: #12149

## Why

The owner asked on 2026-12-30 to delete the tests that find no fault of the product (#12149). The rule that stops new tests of this kind is in #12148. A test of this kind checks the words of a document, a prompt, a docstring or a metric description, or the absence of a removed name. Only a correct change makes it fail, and then an agent repairs the test and learns nothing. The specs demand many of these tests, so the next plan writes them again when only the tests go.

## What Changes

- The change deletes 101 tests and changes 26 tests. In 24 of them it removes the asserts that find no fault. `test_delta_chooses_modified_or_added_from_base_spec` gets another input, and the test of the variables of the outer environment gets a case for `DEVOPS_CLI_CONFIG`.
- The helpers, the constants and the imports that only those tests used go with them.
- Each requirement that demands such a check is removed, or it keeps only its behavior. `openspec validate` refuses a MODIFIED requirement that drops or renames a scenario. Such a requirement is REMOVED, and its behavior comes back as an ADDED requirement with a new name.
- Three requirements were wrong, and no test showed it. The person-only line of a generated `AGENTS.md` names no `devops tf converge`. The implement row sends one step and not three. The onboard row is in `NO_MODEL_ROWS`. The first and the last one are corrected, and the second one is removed.
- The change has a spec delta because the specs state the deleted checks. The product keeps its behavior: under `src/`, only the constant `ROADMAP_AGE_LABELS` goes, which no code reads.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- Documents and instructions: `adr-records`, `agent-instructions`, `docs-cli-reference`, `docs-code-span-paths`, `docs-job-result-bounds`, `docs-site`, `github-app-identity`, `pr-lifecycle-docs`, `review-conventions`, `review-extra-guard`, `security-controls-policy`, `shared-report-layout`, `web-ui-bundle`.
- Metrics: `ci-freshness`, `gateway-failure-rollup`, `github-api-metrics`, `metric-instruments`, `project-metrics-dashboard`, `tag-gateway-budgets`, `telemetry-series-budget`.
- Roadmap jobs: `repos-onboard/service`, `roadmap-alternatives/verdicts`, `roadmap-due-table-naming`, `roadmap-eval-review`, `roadmap-grade-check`, `roadmap-implement-job/stops`, `roadmap-implement-runner`, `roadmap-intake-jev`, `roadmap-intake-priority`, `roadmap-item-claim`, `roadmap-refine/alternatives`, `roadmap-refine/investigation`, `roadmap-retitle`, `roadmap-split`, `roadmap-stage/cleanup`, `roadmap-stage/job`, `roadmap-stage/phases`, `roadmap-sweep`.

### Removed Capabilities

- `sdlc-pages-vue`: its one requirement was a sentence of `docs/SDLC.md`.

## Impact

- Changed: `tests/`, `openspec/specs/`, one unused constant under `src/`, `docs/roadmap/alternatives.md` and the status history of ADR 0081.
- A correct new wording of a document, a prompt or a metric description needs no change of a test.
- No command, setting, metric, manifest or dependency changes.

## Feasibility

**Premise verdict:** holds

- Two agents read each test of the list, and the second one argued against each deletion. A test for which it named a fault of the product is not in the list.
- `git grep -nE 'ROADMAP_PERSON_CAUSE_(OUTFLOW_TOTAL|AGE)' -- src` prints only lines of `src/devops_cli/telemetry/instruments.py`. No code sends the two metrics, and the test of their declaration passed all the same.
- `src/devops_cli/telemetry/instruments.py` says that the implement row has 1 step and 2 results. The spec demanded the words "6 series" for 3 steps, and no test failed.

## Existing Tool Considered

The change deletes code and builds none. Tools that are in the project keep the checks that a person needs:

- `uv run devops docs check` compares each generated page with its source.
- The hook `rumdl-check` finds a link with no target.
- coverage.py and diff-cover, in the CI job `Tests & Coverage`, show product code that loses its only test.
