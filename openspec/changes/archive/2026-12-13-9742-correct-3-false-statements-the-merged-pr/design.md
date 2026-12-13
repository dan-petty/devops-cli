# Design

## Decisions
- The help text names no number of seconds for the start of the pod. The help catalog does not import `DEFAULT_PROBE_POD_START_SECONDS`, and a number in the text can drift from the constant.
- The spec edits are MODIFIED requirements, so the archive merges them into the live specs.

## Rejected alternatives
- Import `DEFAULT_PROBE_POD_START_SECONDS` in the help catalog: it adds a dependency on the config defaults for one sentence.
- Make the timeout include the pod start: it is a behavior change, and the issue says to change no code.
