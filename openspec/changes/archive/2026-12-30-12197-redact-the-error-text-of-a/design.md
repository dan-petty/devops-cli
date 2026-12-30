# Design

## Context

`devops ai benchmark` has two report paths that still store the raw text of an exception of a model client:

- `BenchmarkRunner._evaluate_response` in `src/devops_cli/ai/benchmark/runner.py:673-675` sets `err_msg = str(exc)` and logs `exc`, and line 688 puts the raw text into `PeerGrade.feedback`, which the saved benchmark report holds.
- `_failure_reason` in `src/devops_cli/ai/benchmark/embedding_runner.py:88-91` returns `str(exc)` cut to `CONST_MAX_ERROR_DETAIL_LENGTH`, which is 256 characters (`src/devops_cli/config/constants.py:2159`). The log line at line 440, the terminal line at line 443 and the `error` field of `EmbeddingBenchmarkResult` at line 451 all read that returned reason.

The failed task path of the runner already calls `redact_text(str(exc))` before its log call and before it returns the text (`src/devops_cli/ai/benchmark/runner.py:362`), and the module already imports the helper at line 40.

## Decisions

- **Call the existing `redact_text()` in both paths, with no new helper.** The helper is the masking authority of the project for error text (`src/devops_cli/security/sanitizer.py:1222`) and other modules call it on exception text, for example `src/devops_cli/ai/rag/investigator.py`. A second masking routine would divide the authority over masking.
- **Redact in `_failure_reason`, not at its callers.** `_failure_reason` is the single place that builds the reason text, and line 438 of `embedding_runner.py` uses it for the log, the terminal and the saved result together. Redacting there covers all three outputs with one call.
- **Redact `str(exc)` in the peer evaluation handler, before both uses.** One variable holds the text, and the log call and the `feedback` field read that variable, so the log and the report can never disagree.
- **Redact before the cut in `_failure_reason`.** The GitHub token rule of `redact_text` needs at least 10 characters of body after the `ghp_` prefix (`src/devops_cli/security/sanitizer.py:897-900`), so a fragment of a token that a cut leaves shorter than that is not masked at all. Redacting the whole text first makes the cut fall inside `<masked-github-token>` instead of inside the secret.

## Rejected alternatives

- **Redact the reason after the cut in `_failure_reason`.** Rejected: the cut at `CONST_MAX_ERROR_DETAIL_LENGTH` = 256 characters can land inside a token, and the pattern at `src/devops_cli/security/sanitizer.py:897-900` needs a body of at least 10 characters after `ghp_`, so the remaining fragment is not masked and reaches the log and the report.
- **Mask only in the log call, not in the report field.** Rejected: the issue names the saved report too, and `PeerGrade.feedback` (`src/devops_cli/ai/benchmark/runner.py:688`) and `EmbeddingBenchmarkResult.error` (`src/devops_cli/ai/benchmark/embedding_runner.py:451`) are written to the report file.
- **A new masking helper for the AI benchmark module.** Rejected: `redact_text` at `src/devops_cli/security/sanitizer.py:1222` already masks the secret patterns of the project for every other caller, and the failed task path of the same module already uses it at `src/devops_cli/ai/benchmark/runner.py:362`.

## Risks / Trade-offs

- [A test that asserts only the masked form would pass when the token is absent from the text] → Each test also asserts the presence of `<masked-github-token>`, as the existing test at `tests/ai/benchmark/test_ai_benchmark.py:1132` does.
- [The embedding module gains an import of `devops_cli.security.sanitizer`] → The import is of an existing module that many modules already import, with no new dependency.

## Open Questions

None.
