# Design

## Decisions
- `scorecard.yml` loses the top-level `env` block and gets no replacement.
- `fail_on_publish_error: true` is the check that fails if the problem returns (AGENTS.md rule 11).
- CodeQL default setup is the one owner of the CodeQL analysis. `github/repository.yaml` holds it as `code_scanning_default_setup`.
- No test reads a workflow. `actionlint`, `zizmor` and a live run are the proof.

## Rejected alternatives
- Move `DO_NOT_TRACK` to the job `analysis`: the API check returns `scorecard job contains env vars` (`api/app/server/verify_workflow.go:154` of `ossf/scorecard-infra`).
- Set `DO_NOT_TRACK` on each step: the removed comment at `.github/workflows/scorecard.yml:17` says that no tool of the job reports usage.
- Keep `fail_on_publish_error` false: run 46367976147 ended with success after a refused publication.
- Upload the SARIF file also after a failed step: this adds a condition to the upload step. A failed run already shows the problem, and the next weekly run uploads again.
- Keep `codeql.yml`: its workflow is `disabled_manually`, and `code-scanning/default-setup` returns `configured` for `actions` and `python`.
