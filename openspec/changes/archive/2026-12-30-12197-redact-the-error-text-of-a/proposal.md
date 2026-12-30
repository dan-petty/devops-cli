# Proposal

## Why

`devops ai benchmark` passes the text of a failed task through `redact_text()`, so a credential in a model client's error text reaches neither the log nor the report of the task. Two other error paths of the same command still write the raw exception text: the peer evaluation path of `BenchmarkRunner._evaluate_response` and the failure reason of an embedding run. A model client can put a part of its request or of its response into its error text, so a stored report or a log can hold a credential. This change closes the two paths that #12197 names.

## What Changes

- `BenchmarkRunner._evaluate_response` in `src/devops_cli/ai/benchmark/runner.py` calls `redact_text()` on the exception text of a failed peer evaluation before the `logger.warning` call and before the text goes into `PeerGrade.feedback`.
- `_failure_reason` in `src/devops_cli/ai/benchmark/embedding_runner.py` calls `redact_text()` on the whole reason text before it cuts the text to `CONST_MAX_ERROR_DETAIL_LENGTH`, so the cut cannot split a secret into a part that the mask no longer finds. The log line, the terminal line and the `error` field of the saved embedding report then hold the masked text.
- One test for each path raises an exception with a synthetic GitHub token and asserts that each output holds the masked form and no part of the token value.

Both edited functions are code that the `ai-benchmark` capability describes, and the text they put in a report or a log is observable, so the change carries a spec delta.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `ai-benchmark`: two new requirements state that a failed peer evaluation redacts its exception text before the log call and before the text enters `PeerGrade.feedback`, and that `_failure_reason` redacts the whole reason before it cuts the reason to its maximum length.

## Impact

`src/devops_cli/ai/benchmark/runner.py`, `src/devops_cli/ai/benchmark/embedding_runner.py`, and the tests under `tests/ai/benchmark/`. No dependency, no new module, no new command and no option.

The change fits one pull request.

## Feasibility

The premise was confirmed against the checkout at the commit named in the issue:

- `src/devops_cli/ai/benchmark/runner.py:673-675` reads `err_msg = str(exc)` and `logger.warning("Peer evaluation failed: %s", exc)`, and line 688 builds `feedback=f"Evaluation default due to parsing error: {err_msg}"` from the same raw text. `redact_text` is imported at line 40 and already used at line 362 for the failed task path, so the helper is present but not called here.
- `src/devops_cli/ai/benchmark/embedding_runner.py:88-91` returns `reason[:CONST_MAX_ERROR_DETAIL_LENGTH]` from `str(exc)` with no redaction, and that module imports no redaction helper. Line 438-451 of the same file writes the returned reason to the log, to the terminal through `print_info` and to `EmbeddingBenchmarkResult.error`, which the saved report holds.
- `redact_text` exists at `src/devops_cli/security/sanitizer.py` and masks a GitHub token to `<masked-github-token>`, as the existing test `test_a_failed_benchmark_task_redacts_the_secret_in_exception_text` in `tests/ai/benchmark/test_ai_benchmark.py:1132` shows.

**Premise verdict:** holds

## Existing Tool Considered

The alternatives check of 2026-12-30 in the issue body gives the verdict `none` and names no tool: the searches found general log-redaction libraries, and this change adopts none. It calls the `redact_text()` that the project already uses on error text, and builds no code of its own. The internal code it deletes is none.
