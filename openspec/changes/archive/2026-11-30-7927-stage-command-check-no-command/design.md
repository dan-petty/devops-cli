# Design

## Decisions

- `command_citation_problems` takes the names of the base requirements that `check_gates` holds, and adds the names of the delta of the reply: added, modified, removed and both names of each rename.
- Only a code span that equals a name is a name. A span with one more word or option stays a command.
- A name span does not count as a code span that names `devops`, so the check still reads the commands of the sentences around it.
- A command with a backtick directly before it ends at the next backtick, before the next cited command, and takes all the words of a code span.

## Rejected alternatives

- A backtick as one more end of a prose command in `_PROSE_COMMAND_END`: the command `uv run devops roadmap stage` before the span `<issue>` would lose its argument, and `resolve_devops_argv` would report it as missing.
- A CommonMark parser for the code spans: `markdown-it-py` pairs the backticks of the recorded line as `_CODE_SPAN` does.
- A rule that skips a span whose command misses a required option: `test_plan_with_missing_required_option_is_refused` holds that such a command is refused.
