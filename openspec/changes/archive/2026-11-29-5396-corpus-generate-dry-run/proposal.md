# Proposal: #5396

## Why
`devops review corpus generate --dry-run` (and its `ai review` alias) currently uses the `request-plan` dry-run class and prints a planned `POST <embedding endpoint>/embeddings` request from `plan_review_corpus_generate`, even though `corpus_generate` makes zero network or model requests and only injects defects into local files.

## What Changes
- Reclassify `corpus_generate` (`review corpus generate` and `ai review corpus generate`) to `no-external-request`.
- Replace `render_request_plan(..., plan_review_corpus_generate(...))` with a local dry-run preview showing the target corpus folder, manifest, and files without creating directories or writing files.
- Remove unused `plan_review_corpus_generate` and `_get_review_embedding_target` from `src/devops_cli/review/review_plans.py`.
- Update `openspec/specs/command-dry-run-class/spec.md` (`review-request-plans` and `review-no-external-request`), `tests/commands/test_review_dry_run.py`, and `tests/review/test_review_plan_model_endpoint.py`.

## Capabilities
- `command-dry-run-class` (modified)

## Impact
- `src/devops_cli/commands/review.py`: `corpus_generate` dry-run class and local preview.
- `src/devops_cli/review/review_plans.py`: remove `plan_review_corpus_generate` and `_get_review_embedding_target`.
- `tests/commands/test_review_dry_run.py` and `tests/review/test_review_plan_model_endpoint.py`: updated classifications and new tests.

## Feasibility
Confirmed against `src/devops_cli/commands/review.py` (line 2017-2070) and `src/devops_cli/ai/review/defects.py` (`generate_corpus`, line 1290): `corpus_generate` runs entirely locally with no AI or HTTP client.

## Existing Tool Considered
No external library applies; reuses the repository's existing `no-external-request` dry-run class and read-only `_corpus_sources` walker.
