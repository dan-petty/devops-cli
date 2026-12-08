# Design

## Decisions

1. **`adr_conflict` schema and confirmation in code:**
   Define `AdrConflict(adr: int, option: str, quote: str)` on `AlternativesReply`. Confirmation runs only when `adrs` is non-empty (so repos without `docs/adr/` perform zero extra work or model calls) and `mode != RowMode.OFF`. Code checks:
   - `adr` exists in `decisions` (`adrs` passed into `_verdict_of`).
   - `option` matches at least one item of `_options(adr.options)` that is NOT chosen (`not _says_chosen(opt)`) and is NOT deferred (`not _says_deferred(opt)`), and no chosen option matches `option`.
   - `quote` (whitespace-normalized) appears inside `item.title` + person body outside `CONST_ROADMAP_ALTERNATIVES_*` and `CONST_ROADMAP_REFINE_*` markers (reusing `extract_section_and_outside` from `adr.py:573-576`).
   Any failure logs at `INFO` and drops the proposal.
2. **Persistence, block line, and setting `roadmap.alternatives.adr_conflicts`:**
   Add `AlternativesRecordKey.ADR_CONFLICT = "alternatives.adr_conflict"`. Persist JSON `{"adr": f"{conflict.adr:04d}", "option": conflict.option, "quote": conflict.quote}` when confirmed (or `None` to clear an older key on a recheck without conflict, or when `mode == RowMode.OFF`). Render `ADR <NNNN> conflict: rejected option <option>.` inside the alternatives block (`_block_of`). Log `adr_conflict=<NNNN>` on `log_job_result` when confirmed. Add `adr_conflicts: RowMode = RowMode.PLAN` on `RoadmapAlternativesConfig`.
3. **Refine handling of `adr_conflicts` mode:**
   In mode `plan` (default) or `off`, refine changes no next step, label, or status. In mode `on`, early in `refine_item` (before calling the refine model), if `AlternativesRecordKey.ADR_CONFLICT` is present and `item.job_record.get(AlternativesRecordKey.BODY_HASH) == body_hash_of(current_body)`, return `RefinedItem` with `is_ready=False`, `next_step=NextStep.EDIT`, `record_only=True`, and a comment naming the ADR (`ADR <NNNN>`) and rejected option. Once the body changes and alternatives clears or does not re-record the key, `ADR_CONFLICT` no longer matches `body_hash` and refine proceeds normally.

## Rejected alternatives

- **Trusting model-reported conflicts without prose/option confirmation:** Rejected because model text is unverified and in mode `on` an unconfirmed conflict would halt an item (`src/devops_cli/roadmap/alternatives.py:1367-1415`).
- **Shipping `adr_conflicts` as `on` initially:** Rejected per #5514 gate (`plan` collects 30+ labeled items verified by a second agent before enabling `on`).
- **Posting a separate comment or label instead of job record + block line:** Rejected because `AlternativesRecordKey` + body block already hold structured check state (`store.py:258-274`).
