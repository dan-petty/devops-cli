# Proposal

## Why

One pending proposal with a source that the URL parser refuses, such as `url:https://[your-host`, stops the accept step of its scope (#11851). `accept_proposals` raises `ValueError`, each proposal after it waits, and each later run stops at the same place. The endpoint takes such a source when another address or action text stands before it in the record, and in the other cases the gate raises the same error. A host of `roadmap.brain.url_hosts` that gives no answer stops the run in the same way.

## What Changes

- `propose` refuses a proposal whose web source cannot be read with the new rule `source`, and writes nothing.
- The link check of the accept step gives `checked: false` for a link that cannot be read, for a redirect to such an address and for a host that gives no answer in 10 seconds. It logs the class of a failed request, and it goes on with the next link.
- The gate reads such an address as an action text, as it does for a URL that names no host.
- The observable behavior of `devops brain add`, `devops brain update` and the MCP tools changes: a source that cannot be read is refused. The change therefore has a spec delta.
- Fits one pull request.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `project-brain/proposals`: one MODIFIED requirement for the link check, one ADDED requirement for the refusal of a source.
- `project-brain/gate`: one ADDED requirement for an address that cannot be read.

## Impact

- Code: `src/devops_cli/roadmap/brain_store.py`, `src/devops_cli/roadmap/brain_gate.py`.
- Tests: `tests/roadmap/test_brain_store.py`, `tests/roadmap/test_brain_proposals.py`, `tests/roadmap/test_brain_gate.py`.
- No new library, option, setting, manifest or dependency.

## Feasibility

**Premise verdict:** holds

On 10dab0970 the new test of the accept step fails with `ValueError: Invalid IPv6 URL`. `_link_host` of `brain_store.py`, `source_links` of the same file and `_has_action_text` of `brain_gate.py` call `urlsplit` with a text of a record and no guard. `run_proposals` of `brain_upkeep.py` catches `BrainStoreError` and `ValkeyError` only.

## Existing Tool Considered

`urllib.parse.urlsplit` stays the parser. `httpx2.URL` refuses the same texts with `InvalidURL`, so it needs the same guard. The change builds no parser.
