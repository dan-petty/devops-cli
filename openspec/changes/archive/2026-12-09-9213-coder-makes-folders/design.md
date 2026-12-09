# Design

## Decisions

- The fix is prompt text, because the model already recovers with `shell` and the cost is the first failed call. A rule that the agent reads before its first write removes that call.
- The stage prompt names the capability folders of `specs/` because they are the folders that do not exist. The implement prompt states the general rule only.

## Rejected alternatives

- Add `create_directory` to the file tools: one more tool schema in each request, and the model does not know that a folder is new, so the first write still fails.
- Wrap `write_file` so that it makes parent folders: new code, and a change that upstream can make better.
