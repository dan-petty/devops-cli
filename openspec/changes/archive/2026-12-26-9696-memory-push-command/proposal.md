# Proposal: #9696

## Why

A memory note of an agent stays in the harness and on the machine that wrote it. The owner wants the agents to add their local memories to the project brain (#9643). The brain has the endpoint (#9693), the client (#9694), the fields of a note (#11734), the list of the own ids (#11735) and the end of a deleted note (#11736, #11777). No command reads a local memory store.

## What Changes

- New command `devops brain memory push`. It reads the notes of Claude Code and Kilo of the main checkout, runs the local gate, and sends what the brain lacks: a new note, a changed note, and the end of the entry of a deleted note. It keeps no state file.
- `--dry-run` sends nothing and prints the plan with no title and no text.
- A note that a rule holds back stays on the workstation. The quarantine gets its rule and its identifier, and no text.
- `devops brain list --own-ids` also gives the harness of a note. Without it, a missing folder of one harness looks like deleted notes.
- The metric `devops_cli_brain_memory_push_total` counts the notes by harness and outcome.
- With the global `--dry-run`, the lookup of the repository from the origin runs, because it is a read of the local checkout. Before, each command that needs the repository of the checkout ended with an error.

## Capabilities

### New Capabilities

- `project-brain/memory`: the notes that the push reads, the rules of a note, the local gate, and the comparison with the brain.

### Modified Capabilities

- `project-brain/service`: the row of `--own-ids` holds the harness.
- `command-dry-run-class`: a dry run reads the origin of the checkout.

## Impact

The endpoint and the workstation run two releases of this package. A push to an endpoint with no `harness` in its rows sends the notes and ends no entry. No setting, key or right of the store changes. The change fits one pull request.

The push at the start of the stdio server and the counts of `devops brain status` are not in this change. They are one more item, because this command is of use without them.

## Feasibility

- 326 notes are in the memory folder of the main checkout on 2026-12-26. A script that printed counts only read them with the rules of this change: 213 have a source, 106 have none, 6 have no front matter that YAML can read, and 1 has the type `user`. The gate holds about 39 of the 213 back.
- A test runs each tool call of the endpoint as the real command over the store of the test, so the push, the accept step and the list work together in it.
- With only typed links and web addresses as sources, 24 of the 326 notes have a source. So the short forms of an item and of an ADR count too.

## Existing Tool Considered

`brain-memory` (MIT) keeps memory as Markdown files in a folder of its own. It does not read the notes of Claude Code or Kilo, and it does not write to a store of another project. The change uses `mdit-py-plugins` and PyYAML for the front matter, `platformdirs` for the data folder of Kilo, gitleaks for the secrets, and the gate and the client of the brain. The build costs about 1.2 M tokens and 1 agent-day. It deletes no internal code.
