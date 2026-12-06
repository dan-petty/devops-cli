# Design

## Context

See `proposal.md` - Why. The shape of the current code:

- `Finding._clean_location` (`src/devops_cli/ai/review_schema.py:746`) and `Finding.is_empty` (`src/devops_cli/ai/review_schema.py:700`) call `canonicalize_finding_location` (`src/devops_cli/ai/review_schema.py:343`). That function calls `_extract_embedded_location` (`src/devops_cli/ai/review_schema.py:287`) twice: when the cleaned text holds a space (`src/devops_cli/ai/review_schema.py:352-355`) and as its last fallback (`src/devops_cli/ai/review_schema.py:376`).
- `parse_review_response` (`src/devops_cli/ai/review_schema.py:1224`) builds a `ReviewResult` from the data of a reply. `_review_result_from_dict` (`src/devops_cli/ai/review_schema.py:1195`) first tries `ReviewResult.model_validate(data)` when the object holds `findings`, and otherwise validates each raw finding through `_validate_raw_findings_list` (`src/devops_cli/ai/review_schema.py:1115`). `_review_result_from_list` (`src/devops_cli/ai/review_schema.py:1215`) uses the same per-finding validation.
- `ReviewResult._ensure_finding_items` (`src/devops_cli/ai/review_schema.py:1064`) is a before-validator that runs for every construction of a `ReviewResult`, also for `_report_review` (`src/devops_cli/ai/review/runner.py:1355`), which builds one from the findings that the pipeline collected (`src/devops_cli/ai/review/runner.py:1367`).
- 20 modules under `src/devops_cli/security/` make a display `Finding`, directly or through `to_finding` (`src/devops_cli/security/normalization.py:591`) or `findings_from_sarif` (`src/devops_cli/security/sarif.py:717`).
- Admission parses the location of a candidate with `_parse_candidate_location` (`src/devops_cli/ai/review/pipeline.py:320`), which uses `_parse_location` (`src/devops_cli/ai/review_schema.py:864`), and validates the path in `validate_location` (`src/devops_cli/review/location.py:117`). `_parse_location` already keeps the whole path of `sub dir/b.py:21`: its first group is `sub dir/b.py` and its line is 21.

## Goals / Non-Goals

**Goals:**

- A location that a scanner or the pipeline gives keeps its whole path, including each space.
- A location that a model writes in prose is still extracted.
- The tests run offline and state each behavior of the specs.

**Non-Goals:**

- No change to `_pre_clean_location`, `_parse_location`, admission, the SARIF reader or a scanner adapter.
- No new setting, dependency, message, prompt or document.
- No change to the reply schema: `Finding.location` keeps its aliases and its type.

## Decisions

- **Two named public functions over one private core.** `canonicalize_finding_location` is exact, `canonicalize_model_finding_location` extracts, and a private `_canonicalize_location(location, *, model_text: bool)` holds the body they share. Each call site names its source.
- **The `Finding` validator calls the exact function.** `Finding._clean_location` and `Finding.is_empty` call `canonicalize_finding_location`, so a scanner, the pipeline and a saved session keep the whole path.
- **`parse_review_response` calls the model function.** It rewrites the location of each raw finding of `data` with `canonicalize_model_finding_location` before it dispatches to `_review_result_from_dict` and `_review_result_from_list`. Both shapes of a reply get the rewrite: an object that holds `findings` under a schema key or a synonym, and a list of findings.
- **Move the cases whose expected value is an extracted location to the model function.** The extractor stays, so `test_canonicalize_location_extracts_embedded_canonical_path` in `tests/ai/test_review_loop_hardening.py`, `test_location_canonicalization_drops_surrounding_prose` in `tests/ai/client/test_batch_2_review_defects.py`, the `Embedded location:` entry of `tests/ai/test_structural_positional_oracles.py`, the `In file ...` assertion of `tests/ai/test_prompt_programmatic_functions.py` and `test_a_path_embedded_in_prose_is_extracted_whole` in `tests/ai/test_review_location_paths.py` call `canonicalize_model_finding_location`. The cases whose expected value is `''` stay on the exact function, which still rejects them.
- **One new capability, no MODIFIED requirement.** No requirement in `openspec/specs/` states how a finding location is canonicalized, so the delta adds `review-finding-location`.

## Rejected alternatives

- **A public `extract_embedded` keyword with a default.** It hides the source of a location at each call site, and a wrong default restores this defect: the current function has no keyword and still reads every location as model text at `src/devops_cli/ai/review_schema.py:352-355`. The evidence is `Finding(severity='HIGH', location='sub dir/b.py:21', title='t').location` → `dir/b.py:21` on HEAD `0d4084196`.
- **Put the model rewrite in `ReviewResult._ensure_finding_items`.** `_report_review` builds a `ReviewResult` from pipeline findings at `src/devops_cli/ai/review/runner.py:1367`, and `_ensure_finding_items` (`src/devops_cli/ai/review_schema.py:1064`) runs for that construction too, so a scanner path would be read as prose.
- **Remove embedded-location extraction.** `parse_review_response` would return the whole sentence for a location such as `the defect is in src/a.py:12`, and the tests at `tests/ai/test_review_loop_hardening.py:22` and `tests/ai/test_review_location_paths.py:50` require the extraction.

## Risks / Trade-offs

- A model finding that does not pass through `parse_review_response` keeps its prose. Mitigation: `grep -n "parse_review_response" src/devops_cli` prints its definition at `src/devops_cli/ai/review_schema.py:1224`, the lazy export in `src/devops_cli/ai/review/__init__.py` and `src/devops_cli/ai/review/runner.py:160`, so it is the one parser that builds a `Finding` from a reply. The new parser test states the behavior.
- The exact function keeps prose whole when it holds a path, such as `src/app.py:42 in get_user` → `src/app.py:42 in get_user`, because `_is_structural_path_or_location` (`src/devops_cli/ai/review_schema.py:189`) accepts any text that holds a `/`. Only model text reaches the extractor, and the model parser reads it. A scanner gives a path, not prose.
- A path with a space takes the `_is_structural_path_or_location` branch, so the exact function does not swap a reversed range: `sub dir/b.py:20-12` stays as it is. `_pre_clean_location` still normalizes a `#L` anchor and a `, lines` suffix. No scanner emits a reversed range, and the requirement states the normalizations that the tests assert.

## Migration Plan

None. No record key, setting, manifest or stored session format changes. A session that a scanner wrote before this change keeps the location that it recorded; a new review records the whole path.

## Open Questions

None.
