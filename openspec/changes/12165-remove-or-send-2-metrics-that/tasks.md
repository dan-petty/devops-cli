# Tasks

## 1. Delete the two unused instruments

- [ ] 1.1 In `src/devops_cli/telemetry/instruments.py`, delete the two `Instrument` declarations `ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL` and `ROADMAP_PERSON_CAUSE_AGE`, their entries in the `INSTRUMENTS` tuple (the two lines after `ROADMAP_PERSON_CAUSE_INFLOW_TOTAL`) and their entries in `__all__`. Change nothing else in the module.
  Verification: `! git grep -n -e ROADMAP_PERSON_CAUSE_OUTFLOW_TOTAL -e ROADMAP_PERSON_CAUSE_AGE -e devops_cli_roadmap_person_cause_outflow_total -e devops_cli_roadmap_person_cause_age_seconds -- src/ tests/`
- [ ] 1.2 Confirm that the module imports and that `INSTRUMENTS` holds the 164 instruments that remain. Verification: `PYTHONPATH=src python3 -c "from devops_cli.telemetry.instruments import INSTRUMENTS; print(len(INSTRUMENTS))"` prints `164`.
- [ ] 1.3 Keep the inflow counter and its alert as they are: the diff removes no line that names `ROADMAP_PERSON_CAUSE_INFLOW_TOTAL`, and `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/steps/premise.py`, `k8s/devops/monitoring/prometheus-rules-values.yaml` and `tests/fixtures/prometheus_rules/roadmap_person_cause_tests.yaml` stay untouched.
  Verification: `git grep -n devops_cli_roadmap_person_cause_inflow_total src/devops_cli/telemetry/instruments.py k8s/devops/monitoring/prometheus-rules-values.yaml` prints the declaration and the alert expression

## 2. Regenerate the telemetry document

- [ ] 2.1 Run `uv run devops docs generate` so that the metric table of `docs/TELEMETRY.md`, which `generate_telemetry_docs()` of `src/devops_cli/docs/generator.py` builds from `INSTRUMENTS`, drops the rows of `devops_cli_roadmap_person_cause_outflow_total` and `devops_cli_roadmap_person_cause_age_seconds`. Do not edit the table by hand.
  Verification: `uv run devops docs check`
- [ ] 2.2 Confirm that the regenerated page is the only document in the diff and that the diff removes two metric rows and nothing else. Verification: `git diff --stat -- docs/` names `docs/TELEMETRY.md` only.
- [ ] 2.3 Run the manual documentation hook and the lint target of the repository. Verification: `uv run pre-commit run docs-check --all-files --hook-stage manual` and `make lint`

## Workflow follow-up

- A census that fails when a name of `INSTRUMENTS` appears in no sender under `src/devops_cli`, with an allowlist for the names that a sender builds from a variable: the item asks for the deletion only, and no open issue names this census yet. File it as a follow-up only if a reader wants the guard.

- Pending an agent: after the merge, run `uv run devops docs check` and post in one comment on #12165 that it exits 0.

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
