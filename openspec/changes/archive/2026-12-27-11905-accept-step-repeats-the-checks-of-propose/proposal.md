# Proposal

## Why

The accept step of the project brain does not repeat the limits, the rights and the ids that `propose` checks (#11905). It checks the form of each field (#11885) and runs the gate over the title, the body and the sources. The writer then copies `provenance`, `marks`, `topic` and `variants` into the durable entry, and no gate reads their text.

`propose` refuses such a proposal. The store user of the endpoint can write `brain-pending-ws*` directly (`docs/CLUSTER.md`), so a waiting record does not prove that `propose` took it.

## What Changes

- `propose` and the accept step check a request with one function, `_check_request`: caller, limits, identifier, rights and gate. The accept step makes the request again from the waiting record. A record that fails is refused with the rule of `propose`, in the modes `on` and `plan`, also one of an op that the step does not decide: a direct write has no end, and the alert `BrainProposalBacklog` counts it.
- The gate also reads the names of the client and of the harness. A mark that the gate finds goes to the entry, and no mark of the record goes away.
- `propose` refuses an identifier that is no id with the new rule `identifier`. Until now it took one, and the accept step refused the update later as one of no entry.
- `propose` refuses a text with half of a surrogate pair with the new rule `text`. No output can encode it, and the accept step leaves out a record with one (#11885). Until now a title or a source with one waited, and a body with one raised `UnicodeEncodeError`.
- The strict model of a pending record has a closed form for each id, rev, mark and name of `provenance`. A record with another one is damaged and stays, as #11885 decided.
- The writer copies no `topic` and no `variants`. Only a job proposal has them, and the accept step decides none.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `project-brain/proposals`: three ADDED requirements and one MODIFIED requirement.

## Impact

- Code: `src/devops_cli/roadmap/brain_store.py`, `brain_pending.py`, `brain_proposals.py`; the description of `devops_cli_brain_proposals_total`.
- Tests: `tests/roadmap/test_brain_pending.py` (new). Tests that sent `wrong-1`, `entry-0` or a text as an identifier now send an id.
- A waiting record of an older release is accepted as before, but three. An `update` whose identifier is a text was refused before with another reason. A note whose repository `service.repos` no longer holds is refused. A record with half of a surrogate pair in its title or in a source is left out as damage.
- Fits one pull request with #11904, which edits the same model.

## Feasibility

**Premise verdict:** holds

A test wrote each value into a waiting record of `propose` and ran the accept step on the commit before this change:

| Record | Result |
| :--- | :--- |
| kind `zz`, a title of 5,000 characters, a body of 300 kB, an empty title and body, 100 sources | an entry with that value |
| identifier `_canary` | the entry takes the place of the field that the restore test reads |
| a text of the form of a secret in the harness, in `marks`, in `topic` or in `variants` | an entry with that text |

## Existing Tool Considered

`propose` already holds each limit, and `brain_gate` holds the gate. This change calls them again and adds two rules: `identifier` and `text`.
