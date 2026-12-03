# Proposal: #5245, #5246 and #5502

## Why

Three items change the same records. #5245 sets the Valkey key classes and the durable copy of the brain insights (owner decision 6 of #5233). #5246 makes the job limits settings with soft caps and hard ceilings. #5502 records the pipeline split of tracker #5482: one pure function, `due_jobs`, names the due work, and no job writes a due mark. Each item asked for a record that amends ADR 0021. ADR 0021 has five amendments (ADR 0023, #4792, #5056, #5061 and the owner decision in #5974), and its Status History lists 13 facts that the code changed. `docs/adr/README.md` line 69 says that after the third amendment, or when the body contradicts the code, the next change supersedes the record. So an amendment of ADR 0021 is not allowed, and the three items go in one pull request that supersedes it.

## What Changes

- Three new records, in the order of the trackers: ADR 0047 (#5245), ADR 0048 (#5246) and ADR 0049 (#5502). Together they supersede ADR 0021. Each record restates the rules and the rejected options of ADR 0021 in its topic, with 1,000 words or fewer.
- ADR 0047 amends ADR 0023 sections 3 and 4. ADR 0048 amends ADR 0023 sections 1, 3 and 4, and ADR 0025 section 3. ADR 0049 amends ADR 0009.
- ADR 0021 gets `status: superseded`, `superseded-by` and one Status History line. ADR 0009, ADR 0023 and ADR 0025 get `amended-by` and one dated line each. `devops docs generate` writes the index.
- The citations of ADR 0021 in `src/` and `tests/` move to the record in force (49 lines, comments and descriptions only). The comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` gets the new count of records and tokens.
- A new page, `docs/roadmap/jobs.md`, holds the job table, the parts of a unit and the contract of a step, which the README sends out of the records. The documents that cite ADR 0021 or describe a due mark as live get the new records.
- The owner-only class `spend caps` of the question resolver (`src/devops_cli/roadmap/resolve.py`) quotes ADR 0048 in place of ADR 0021. A new test makes sure that each quote is in its source, and that no later record supersedes the source. The other changes alter no behavior that a consumer sees: they change records, documents, comments and setting descriptions.

## Capabilities

- `roadmap-resolve`: MODIFIED requirement "Owner-only classes and owner-decision index"; ADDED requirement "Owner-only quotes come from sources in force".

## Impact

- The alternatives check reads 33 records in force with 9,274 tokens of options, under its cap of 10,700 tokens, with more than 1,000 tokens of margin.
- The plans of #4563, #4564, #4565 and #4687 follow ADR 0047. #5504 builds `due_jobs` after ADR 0049.
- The change fits one pull request.

## Feasibility

- `docs/adr/README.md:69` and the Status History of ADR 0021 (lines 287 to 350) show the five amendments and the 13 facts out of date.
- `git grep -n 'def due_jobs' src/` finds nothing, and `git grep -n -i 'due mark' src/` finds only a comment that says there is none: the code writes no due mark today.
- `uv run devops ci test tests/invariants/test_adr_records.py tests/invariants/test_adr_superseded_citations.py tests/roadmap/test_roadmap_adr.py` passes with the three records.

## Existing Tool Considered

MADR 4 and the rules of `docs/adr/README.md`, with the record checks of `src/devops_cli/docs/adr_records.py`. No new tool. The change deletes no code.
