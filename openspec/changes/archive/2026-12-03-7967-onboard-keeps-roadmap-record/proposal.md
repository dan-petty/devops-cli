# Proposal: #7967

## Why

The Service job `onboard` removes the work of intake and refine from its onboarding issue (#7967). `_sync_onboarding_issue` of `src/devops_cli/github/onboard/service_onboard.py` compares the full body of the issue with its rendered text. Intake and refine add the roadmap record and the section of refine to that body. The two texts then differ in each round, and the job writes its text alone. Refine reads the item as new and judges it again.

## What Changes

- `_sync_onboarding_issue` compares its rendered text with the text of the job in the body: the body without the record block, up to the first job block.
- A write replaces only the text of the job. It keeps the job blocks and the roadmap record.
- A round whose text is unchanged sends no write, also when the body holds a record or a job block.
- The change carries a spec delta: the body that the job writes in the issue is behavior of the Service that a consumer observes.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `repos-onboard`: the requirement `Marker-identified onboarding issue is idempotent and redacted` says which part of the body the job compares and writes.

## Impact

- Code: `src/devops_cli/github/onboard/service_onboard.py`
- Tests: `tests/github/onboard/test_service_onboard.py`
- Service: refine no longer judges an unchanged onboarding issue again after each round of `onboard`.
- The change fits one pull request.

## Feasibility

- The premise holds on `origin/main`: `_sync_onboarding_issue` compares `str(existing.get("body") or "")` with the rendered text and sends `PATCH` with the rendered text alone.
- The edit history of an open onboarding issue (GraphQL field `userContentEdits`) shows the loop. It held 36 edits, each by the Service, in pairs about each 4 hours: 1238 characters without the record, then 1848 characters with it.
- `split_record` on the live body of that issue gives 1238 characters and no job block. On a live body with a section of refine, the first span of `block_marker_spans` starts at the start marker of refine. For both bodies, `with_record` of the parts gives the live body again, byte for byte.
- The three new test cases failed before the fix with `['PATCH /repos/example-org/app/issues/1'] == []` and with a body that held the rendered text alone.

## Existing Tool Considered

In use, with no new tool and no new library: `split_record`, `record_block` and `with_record` of `src/devops_cli/roadmap/stores/store.py` read and write the record block, as `write_issue_body` of the GitHub store does. `block_marker_spans` of `src/devops_cli/roadmap/body_hash.py` finds the job blocks. The change deletes the comparison of the full body and the write of the rendered text alone.
