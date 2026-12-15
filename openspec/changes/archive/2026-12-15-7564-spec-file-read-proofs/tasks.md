# Tasks

- [x] Run the #7564 census across `openspec/specs/` and classify in-scope file-read, passive-read, `ci-*`, and deleted-prompt scenarios.
- [x] Write `MODIFIED` and `REMOVED` OpenSpec deltas across all 45 in-scope capabilities and validate with `openspec validate 7564-spec-file-read-proofs --strict`.
- [x] Archive `7564-spec-file-read-proofs` to apply deltas to `openspec/specs/`.
- [x] Remove the sentence-reader tests named by the removed scenarios and run `pytest` on each modified test file.
- [x] Verify `openspec-validate`, `docs-check`, `roadmap_stage_change` absence, requirement counts <= 80, and before/after census results.
