# Proposal: #8530

## Why

The display `Finding` drops the start of a scanner path that holds a space (#8530). `Finding._clean_location` (`src/devops_cli/ai/review_schema.py:746`) calls `canonicalize_finding_location` (`src/devops_cli/ai/review_schema.py:343`). When a location holds a space, that function reads it as model text: it calls `_extract_embedded_location` (`src/devops_cli/ai/review_schema.py:287`) and keeps the last token that looks like a path. On this branch `Finding(severity='HIGH', location='sub dir/b.py:21', title='t').location` gives `dir/b.py:21`. Review admission then rejects the finding as `path-not-in-commit` (`src/devops_cli/review/location.py:108`), because no file of the commit has that path. #1550 makes the SARIF reader decode `%20` to a space (`src/devops_cli/security/sarif.py:669`), so a Ruff path with a space now reaches this validator.

## What Changes

- `canonicalize_finding_location` becomes exact. It keeps each space inside a path, and it still normalizes a markdown link, a `#L` anchor and a `, lines` suffix. It calls no embedded-location extractor.
- The new `canonicalize_model_finding_location` keeps today's behavior for text that a model writes: it extracts the location embedded in prose.
- `Finding._clean_location` and `Finding.is_empty` call the exact function. A scanner, the pipeline and a saved session build their display finding through it.
- `parse_review_response` calls the model function on the location of each raw finding of a reply, before it builds the `Finding`. Only model text enters the extractor.
- The prose cases of the existing tests move to the model function. New tests state the exact function, the `Finding`, the model parser and admission of `sub dir/b.py:21`.
- The change alters the location of a review finding, which a consumer observes, so it carries a spec delta. It fits one pull request.

## Capabilities

### New Capabilities

- `review-finding-location`: how the location of a review finding is canonicalized from a scanner and from text that a model writes.

### Modified Capabilities

None. No existing requirement states the canonicalization of a finding location.

## Impact

- `src/devops_cli/ai/review_schema.py`: the two `_extract_embedded_location` calls of `canonicalize_finding_location` go, the private core and `canonicalize_model_finding_location` are added, and `parse_review_response` reads the raw finding locations with the model function.
- `tests/ai/test_review_location_paths.py` and `tests/ai/review/test_pipeline.py`: the new tests of the exact function, the `Finding`, the model parser and admission.
- `tests/ai/test_review_loop_hardening.py`, `tests/ai/test_structural_positional_oracles.py`, `tests/ai/test_prompt_programmatic_functions.py` and `tests/ai/client/test_batch_2_review_defects.py`: the prose cases move to `canonicalize_model_finding_location`.
- 20 modules under `src/devops_cli/security/` build a display `Finding`, directly or through `to_finding` or `findings_from_sarif`: `grep -l "Finding(\|to_finding(\|findings_from_sarif" src/devops_cli/security/*.py | wc -l` prints 20. One validator fixes each of them; none is removed, restricted or allowlisted.
- No setting, record key, manifest, dependency, prompt, command or document changes. A finding at a path with a space keeps that path in `review.md`, in `findings.json` and in the session's SARIF.

## Feasibility

- `uv run python -c "from devops_cli.ai.review_schema import Finding; print(Finding(severity='HIGH', location='sub dir/b.py:21', title='t').location)"` prints `dir/b.py:21` on this branch (HEAD `0d4084196`). The premise holds.
- `grep -n "def canonicalize_finding_location" src/devops_cli/ai/review_schema.py` prints line 343. Lines 352-355 hold `if " " in loc:` and the first `_extract_embedded_location` call, and line 376 holds the second.
- `grep -n "findings_from_sarif" src/devops_cli/security/ruff.py src/devops_cli/security/golangci_lint.py` prints `ruff.py:223` and `golangci_lint.py:245`. `src/devops_cli/security/sarif.py:669` `from_sarif` is in this tree, and `tests/security/test_sarif_ingestion.py:425` asserts that `%20` becomes a space. So a scanner path with a space reaches the validator.
- A probe of `_pre_clean_location`, `_extract_base_file_path`, `_LOCATION_REGEX` and `_is_structural_path_or_location` on the tree gives `loc='sub dir/b.py:21'`, `base='sub dir/b.py'`, no `_LOCATION_REGEX` match and structural `True`. The exact function therefore returns `sub dir/b.py:21` once the two embedded calls go. The same probe gives `sub dir/b.py:7` for `sub dir/b.py#L7` and `sub dir/b.py:12-20` for `sub dir/b.py, lines 12-20`, and it gives `docs/café/résumé.md:7` and `node_modules/@scope/pkg/index.js:3` whole.
- The tests that rely on the extractor: `tests/ai/test_review_loop_hardening.py:22-32`, `tests/ai/client/test_batch_2_review_defects.py:180-182`, `tests/ai/test_review_location_paths.py:50`, `tests/ai/test_structural_positional_oracles.py:32` and `tests/ai/test_prompt_programmatic_functions.py:77`.
- `uv run pytest -n 4 tests/ai/test_review_location_paths.py tests/ai/test_review_loop_hardening.py tests/ai/test_structural_positional_oracles.py tests/ai/test_prompt_programmatic_functions.py tests/ai/client/test_batch_2_review_defects.py tests/ai/review/test_pipeline.py` passes before the change.
- Not confirmed: a live scan through a Ruff binary on a tree with a space. The plan states the reader behavior through `tests/security/test_sarif_ingestion.py` and the admission test, not through a live scanner.

## Existing Tool Considered

The alternatives check of 2026-12-05 recorded the verdict `none` and found no open, maintained library that parses or canonicalizes a scanner location such as `sub dir/b.py:21` (see the alternatives block of the issue body). The need is one function of this project's schema module, so the change adds no dependency and builds no new component. The written cost is about 40 lines of code, 5 tests and 5 moved test cases: about 30 minutes and about 10k tokens to build, keep and fix until it matches a tool. The change deletes the two `_extract_embedded_location` calls of `canonicalize_finding_location` (`src/devops_cli/ai/review_schema.py:352-355` and `:376`) and no other code.
