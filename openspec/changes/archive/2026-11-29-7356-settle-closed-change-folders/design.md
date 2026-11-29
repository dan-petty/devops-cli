# Design

## Decisions
- Check every requirement in `3077-an-agent-that-needs-a-decision` and `3447-read-named-pull-request-files` with passing `pytest` runs before running `devops openspec archive`.
- Move all nine unbuilt task groups of `2176-use-mutation-to-merge-or-delete` to open continuing issue `#6420`, record the handoff on `#2176`, and delete the `2176` folder.
- Delete `1327-infra-commands-edge-fakes` and `3782-the-placement-rule-fits-the-nvme` after checking `src/devops_cli/commands/tf.py` and `k8s/README.md`, and comment on `#1327` that plan `#2872` was not built.

## Rejected alternatives
- Archive without running tests: rejected because untrue requirements could enter `openspec/specs/`.
- Reopen `#2176` or keep stale folders: rejected because `#6420` already continues `#2176` and stale folders trigger `cleanup` noise.
