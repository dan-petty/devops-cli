# Design

## Context

See proposal.md — Why. The facts that shape the approach:

- `digest_lines` (`src/devops_cli/roadmap/brain_durable.py:466-501`) collects the durable entries of a readable scope and the pending records that `_pending_records` gives for `digest.client`, then ranks by kind priority and recency, and cuts between two lines at `max_chars` (at most `DIGEST_MAX_CHARS`, 8,000, `src/devops_cli/roadmap/brain_durable.py:56`).
- `_pending_records` selects by `record.get("author") == author` only (`src/devops_cli/roadmap/brain_durable.py:352-360`). Its three readers are `_pending` for search (`src/devops_cli/roadmap/brain_durable.py:368`), `read_entry` for show (`src/devops_cli/roadmap/brain_durable.py:417`) and `digest_lines`.
- Every pending record that the store writes holds `op` (`src/devops_cli/roadmap/brain_store.py:725`). `CONTENT_OPS` is the frozen set `{"add", "update"}` (`src/devops_cli/roadmap/brain_store.py:61`), and the workstation class has 6 ops (`src/devops_cli/roadmap/brain_store.py:64`), so 4 of them carry no text: `confirm`, `stale`, `wrong` and `tombstone`. `_check_schema` refuses an `add` or `update` with an empty title or body, and refuses another op with no identifier (`src/devops_cli/roadmap/brain_store.py:396-403`). `devops brain feedback` sends `kind=""` with no title and no body (`src/devops_cli/commands/brain.py:383`).
- The digest of another harness applies the visibility rule `_start_digest` (`src/devops_cli/roadmap/brain_visibility.py:92-102`), which keeps an entry of the same client from another harness that is unmarked. `digest_lines` calls it through `rule.admits`.

## Goals / Non-Goals

**Goals:**

- A start digest holds no line for a pending feedback proposal of the client.
- A start digest holds the line of a pending `add` and of a pending `update` of the client from another harness, with its title and body.

**Non-Goals:**

- The `brain list` rows of pending proposals, which hold none today (`list_entries` reads the entries hash only, `src/devops_cli/roadmap/brain_durable.py:450`).
- Search, show and list of pending feedback proposals of the caller.
- The line form of a digest line (`_digest_line`, `src/devops_cli/roadmap/brain_durable.py:515-520`).

## Decisions

### D1. Filter the pending proposals of the digest by `op` in `digest_lines`

`digest_lines` imports `CONTENT_OPS` from `devops_cli.roadmap.brain_store` and adds a pending record only when `record.get("op") in CONTENT_OPS and rule.admits(record)` (`src/devops_cli/roadmap/brain_durable.py:488-490`). A record with no `op`, which the store never writes (`src/devops_cli/roadmap/brain_store.py:725`), stays out. The docstring of `digest_lines` names the rule.

- Chosen: `CONTENT_OPS`. The repository keeps each classifying table beside its one owner (CONTRIBUTING.md, "Closed Lists and Standard Parsers"), and `CONTENT_OPS` already decides which proposals the store requires a title and a body of (`src/devops_cli/roadmap/brain_store.py:396`), so the digest reads the same table as the store that wrote the record.
- Rejected: filtering inside `_pending_records` (`src/devops_cli/roadmap/brain_durable.py:352-360`). Its other two readers would lose the pending feedback proposal of the caller: `read_entry` for `proposal:<id>` (`src/devops_cli/roadmap/brain_durable.py:417`) and `_pending` for search (`src/devops_cli/roadmap/brain_durable.py:368`), which `openspec/specs/project-brain/service/spec.md:146` and the test `test_show_reads_a_proposal_of_its_own_client_only` (`tests/commands/test_brain_commands.py`) hold.
- Rejected: keeping a pending record whose title or body is not empty. A non-content op may hold text: `_check_schema` refuses an empty title or body for `add` and `update` only, and it accepts a title or a body on any op (`src/devops_cli/roadmap/brain_store.py:396-403`), so a feedback record with a body would keep its line and a `tombstone` from a writer that fills a title would return. The op names the kind of proposal; the stored text does not.

## Rejected alternatives

- Filter inside `_pending_records`: evidence `src/devops_cli/roadmap/brain_durable.py:368`, `src/devops_cli/roadmap/brain_durable.py:417` and `openspec/specs/project-brain/service/spec.md:146` (search and show of the own pending proposal).
- Filter by a non-empty title or body: evidence `src/devops_cli/roadmap/brain_store.py:396-403` (the store requires text of `add` and `update` only, and accepts text on any other op).

## Risks / Trade-offs

- A pending record of a form the store no longer writes, with no `op`, drops out of the digest: the store writes `op` on each record (`src/devops_cli/roadmap/brain_store.py:725`), and the repository keeps no compatibility with an older form (CONTRIBUTING.md, "Pre-1.0 Alpha Status").
- The test helper `_seed_pending` of `tests/commands/test_brain_commands.py:628-644` writes no `op`, so the existing case `test_a_digest_holds_the_own_pending_entries_of_other_harnesses` (`tests/commands/test_brain_commands.py:800-808`) would lose its pending line. The change gives that helper the default `"op": "add"`, which is the op of a written note, so the case keeps its meaning.

## Open Questions

None.
