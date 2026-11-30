# Design

## Decisions
- `scorecard.yml` loses the top-level `env` block and gets no replacement.
- `fail_on_publish_error: true` is the check that fails if the problem returns (AGENTS.md rule 11).
- The step `Upload to code-scanning` runs `if: ${{ !cancelled() }}`. The publication and code scanning are two outputs of one scan. `main.go` of `ossf/scorecard-action` v2.6.0 writes the results file, then publishes. When the analysis wrote no file, the upload step fails also and names the missing file.
- CodeQL default setup is the one owner of the CodeQL analysis. `github/repository.yaml` holds it as `code_scanning_default_setup`.
- No test reads a workflow. `actionlint`, `zizmor` and a live run are the proof.

## Rejected alternatives
- Move `DO_NOT_TRACK` to the job `analysis`: the API check returns `scorecard job contains env vars` (`api/app/server/verify_workflow.go:154` of `ossf/scorecard-infra`).
- Set `DO_NOT_TRACK` on each step: the API check permits it, but a GitHub code search for `DO_NOT_TRACK` gives 0 matches in `actions/checkout`, `ossf/scorecard-action`, `ossf/scorecard` and `github/codeql-action`.
- Keep `fail_on_publish_error` false: run 46367976147 ended with success after a refused publication.
- Give the upload step no condition: a refused publication then stops each upload to code scanning until a person fixes the cause. That breaks the requirement "Weekly Scorecard workflow".
- Add `hashFiles('results.sarif') != ''` to the condition: it skips the upload with no message if a successful analysis writes no file.
- Keep `codeql.yml`: its workflow is `disabled_manually`, and `code-scanning/default-setup` returns `configured` for `actions` and `python`.
