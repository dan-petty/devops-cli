# Design

## Decisions

- The text of the job is the body without its record block (`split_record`), up to the first job block (`block_marker_spans`). Refine and the alternatives job write their blocks at the end of the body, so all text from the first job block on belongs to other jobs.
- The job compares the two texts without the white space at their ends, as `hash_text` of `body_hash` does. Refine removes the line break at the end of the text before it adds its section.
- A write holds the rendered text, one empty line, the kept job blocks, and the record block that `record_block` gives for the record of the issue. `with_record` adds the record block. This is the form in which refine and the store write the body, so the next round reads the same text.

## Rejected alternatives

- Compare the full body: `_sync_onboarding_issue` did this (`str(existing.get("body") or "") != body`). The body differs after intake adds the record, so each round wrote.
- Add a start marker and an end marker to the text of the job: each open onboarding issue then needs a migration of its body, and `block_marker_spans` already gives the end of the text.
- Write through `write_issue_body` of the GitHub store: it reads the issue again before the write, and the job already holds the issue from the listing of `_find_open_onboarding_issue`. The job calls the same functions (`record_block`, `with_record`) on that body.
