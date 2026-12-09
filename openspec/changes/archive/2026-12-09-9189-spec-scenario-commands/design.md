# Design

## Decisions

- The mark is `*(example)*` after the closing backtick, as in the path check. One mark means one thing across the docs check: this span is not a thing to resolve. The collector removes a marked span before it reads the line, so the line numbers stay those of the spec.
- Only step lines are read. A requirement line names a command in prose, often the one that a scenario refuses, and a step line is the proof that runs.
- A real defect is corrected to the command that the tree takes, and the scenario keeps its meaning. A step that has no equivalent now (`devops gh workflow run`) names the action of a person instead.
- A scenario of a removed option cannot be corrected, and a mark would hide the defect. The stage specs lose the requirements of `--plan`, `--dry-run` and `--filter`/`--limit` in the delta (REMOVED), and three scenarios of the removed options and one reworded scenario in the spec files, because archive refuses a MODIFIED block that omits a scenario.

## Rejected alternatives

- A rule that every scenario of an error path is exempt: no tool can tell an error path from a stale scenario, and 73 of the 129 findings are told apart by the mark in one line.
- A mark on the stale stage scenarios: it keeps the scenario and hides that its option is gone (`devops roadmap stage --help` lists no `--plan`).
- Check the requirement lines as well: they quote removed commands as the subject of a refusal, so each needs the mark too, and the proof is in the step line.
