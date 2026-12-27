# Proposal

## Why

One pending record with a field that has no right form stops the accept step of the project brain (#11885). `_proposal` reads `sources` with no check, so `null` and `7` raise `TypeError`, and the writer function raises for eight other fields. `brain_upkeep.run_proposals` catches only the errors of the store, so the daily run ends and decides no proposal after the record. The same happens each day until the pending field is gone: 45 days after the write of `propose`, or never after a plain `HSET`, which removes the end of a field. Such a record also keeps the alert `BrainProposalBacklog` on, because the gauges of the pending hashes read its `created_at`.

`propose` never writes such a record. The store user of the endpoint can write `brain-pending-ws*` directly (`docs/CLUSTER.md`), so `propose` is not the only writer.

## What Changes

- The accept step reads a pending record through a strict model of the form that `propose` writes. The id, the scope and the origin class of the record must name the field and the hash that hold it.
- A damaged record gets no decision and counts as none. Each run writes one `brain_left_out` log line that names the field and holds no text of the record.
- A run in mode `on` gives the field of a damaged record the end of a proposal, 45 days, unless it ends before that.
- The gauges `devops_cli_brain_pending` and `devops_cli_brain_proposal_oldest_age_seconds` read the records through the same model and leave out a damaged one. So the alert means a real backlog.
- The mode `plan` reads the records in the same way and changes no field.
- A `retire` or `supersede` of the curator that names the kind `decision` is refused with the rule `decision`. Until now the writer function raised for it and stopped the scope.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `project-brain/proposals`: one ADDED requirement.
- `project-brain/endpoint`: one ADDED requirement.

## Impact

- Code: `src/devops_cli/roadmap/brain_pending.py` (new), `brain_proposals.py`, `brain_state_metrics.py`, `brain_store.py`; the descriptions of the two gauges.
- Store: the accept step sends `HEXPIRE` as the user `brain`, whose rule `+@all -@dangerous` covers it. No rule of the ACL changes.
- Docs: `SECURITY.md`, `docs/TELEMETRY.md`, and the alert `BrainProposalBacklog` in `k8s/README.md`.
- Tests: `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_brain_records.py`, `tests/roadmap/test_brain_state_metrics.py`. A waiting `record` whose `sources` is a text or `[7]` was refused with the rule `link` and is now left out.
- No field, key, setting or command changes. Each record that `propose` writes is read as before, but one with half of a surrogate pair in its title or in a source: no output can encode it, so it is damaged now.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

A test that wrote 10 bad values into each field of five kinds of pending record found these results on the commit before this change:

| Field | Result |
| :--- | :--- |
| `sources`, `provenance`, `marks`, `variants` | `TypeError` or `ValueError`, and no later proposal is decided |
| `sources` of `[7]` or of a text | the entry is accepted as one that names a source, and it holds no link |
| `kind`, `title`, `body` | `KeyError` when the field is missing; an entry with a `null` or a number as its text |
| `scope` that is no repository | `ValidationError`, with the value in its message |
| `origin_class` | `KeyError` or `ValueError`; `BrainStoreError` for a `record`, a `tombstone` or a verdict |
| `target_rev` | the verdict is refused with the rule `changed`, and its field is deleted |

## Existing Tool Considered

Pydantic is a dependency, and `roadmap` uses it for its other records. A strict model holds the form of each field in one place and gives the name of the first wrong field without its value. The checks by hand of `_proposal` covered 7 of 24 fields.
