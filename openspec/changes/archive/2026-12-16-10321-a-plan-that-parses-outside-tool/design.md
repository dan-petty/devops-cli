# Design

## Decisions

- **The source is one line.** `Sample source:` holds a link, or a code span with a command. A code span that names `tests/` is no command.
- **The trigger is narrow.** `publish` asks for the line when one paragraph says that the code parses or decodes output and holds a command of a tool with `--format json`, `--output json`, `--output-format json` or `-o json`. `devops` and `openspec` are tools whose output the project owns. A verification line and a post-merge step run a command and parse nothing. A probe of 412 change folders matched 3, with commands of `kubectl`, `kube-linter` and `kilo`.
- **The prompt holds the general rule.** Text output and library replies have no flag to find, so the prompt asks for the line for each outside output.

## Rejected alternatives

- **A required line in each plan that says whether it parses outside output.** A missing line would refuse a plan that parses nothing, and one refusal costs a whole agent run.
- **A trigger on each command that asks for JSON, in any paragraph.** The same probe matched 10 folders in place of 3, also for spans that hold only the option `--format json`.
