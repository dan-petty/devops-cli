# Design

## Decisions

### D1: A separate counter with a closed class list

`devops_cli_roadmap_shell_calls_total` has `row`, `toolset`, `command_class` and `error_class`. The class is the first word of the command, after `redact_text` and the base name of a path, when it is one of `pytest`, `git`, `make`, `uv`, `python`, `ruff`, `mypy`, `devops`, `pre-commit`, `npm`, `pip`, `cargo`, `go`, `sh`, `bash`, `ls`, `cat`, `grep`, `rg`, `sed`, `find`, `tofu`, `kubectl`, `docker`, `podman`, `curl`, `test`, `echo`, `cd`, `sleep`. Any other word, and a word that `redact_text` changes, is `other`. The set is fixed, so the series count is bounded.

### D2: The span attribute

`on_execute` sets `shell.command_class` on the current span. The class goes to the finished event through the `tool_call_id`, as the `mode` does.

## Rejected alternatives

- A `command_class` label on `devops_cli_roadmap_tool_calls_total`: every other tool would add a series with an empty class. A separate counter has no such series.
- The first word as a free label value: unbounded cardinality and a path to a secret (`SECURITY.md` rule 10). The fixed list with `other` bounds both.
