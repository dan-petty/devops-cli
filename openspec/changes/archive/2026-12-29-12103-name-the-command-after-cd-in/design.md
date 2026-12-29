# Design

## Context

See `proposal.md` - Why for the motivation. The current state that shapes the approach:

- `command_class` at `src/devops_cli/roadmap/tool_metrics.py:98-108` splits the command text on white space, removes leading `NAME=value` words, and reads one word.
- `tree-sitter-bash==0.25.1` is a pinned dependency (`pyproject.toml:57`). `src/devops_cli/ai/ast/engine.py:56-68` maps `bash` to `("tree_sitter_bash", "language")`, and `:590-593` loads `tree_sitter.Language(tree_sitter_bash.language())` into `tree_sitter.Parser` through `importlib`.
- The class is read by three consumers in the same module: the span attribute `shell.command_class` (`tool_metrics.py:365`), the label `command_class` of `devops_cli_roadmap_shell_calls_total` (`:318`) and of `devops_cli_roadmap_tool_calls_total` (`:468`), and the rule that exit code 1 of `grep`, `rg`, `test` or `diff` is `empty` (`:175`, `:190`).

Sample source: https://github.com/tree-sitter/tree-sitter-bash/blob/v0.25.1/src/node-types.json and the capture command `uv run --no-sync python -c "import tree_sitter, tree_sitter_bash; print(tree_sitter.Parser(tree_sitter.Language(tree_sitter_bash.language())).parse(b'cd /work/repo && pytest -q x.py').root_node)"`

The node shapes that the change reads, from that capture command run with `tree-sitter-bash==0.25.1`:

```text
cd /work/repo && pytest -q x.py   -> (program (list (command name: (command_name (word)) argument: (word))
                                                     (command name: (command_name (word)) argument: (word))))
cd /work/repo; git status         -> (program (command ...) (command ...))
cd a && cd b && make test         -> (program (list (list (command ...) (command ...)) (command ...)))
cd x && pytest -q | tee log       -> (program (list (command ...) (pipeline (command ...) (command ...))))
uv run pytest -q                  -> (program (command name: (command_name (word)) argument: (word) argument: (word) argument: (word)))
FOO=1 make test                   -> (program (command (variable_assignment ...) name: (command_name (word)) argument: (word)))
uv run pytest -q "unterminated    -> root node has_error = True
```

## Goals / Non-Goals

**Goals:**

- The class names the command that runs, past a leading `cd` and a `uv run` wrapper, and stays a value of the closed set that `SHELL_COMMAND_CLASSES` and `other` give.
- No argument or output text becomes a label or an attribute value.

**Non-Goals:**

- Change `RoadmapToolErrorsRise`, its limits or its exclusion of `command_class="pytest"`.
- Change `SHELL_COMMAND_CLASSES` or add a value to it.
- Read a command that is not Bash, such as PowerShell.

## Decisions

- **Parse the command with `tree-sitter-bash`.** A module-level helper `_bash_parser()` builds one `tree_sitter.Parser` lazily with `tree_sitter_bash.language()`, as `engine.py:590-593` does, and returns `None` when the import fails. The command is encoded to UTF-8 with `errors="replace"` for the parse.
- **Walk the tree in source order and read `command` nodes.** A simple command is a node of type `command`; its word is the text of its `name` field, which tree-sitter gives as the `command_name` node. The walk is a pre-order walk of named children that reads the word of the first `command` node it finds and does not descend into that node. It skips a node whose word, after `redact_text` and the base name of a path, is `cd`, and continues. The first `command` node that is not `cd` gives the word. A command that holds only `cd` nodes gives `cd`.
  - `cd /work/repo; git status` has its two commands as children of `program`, and `cd /work/repo && pytest -q` as children of `list`; the walk visits both in source order, so it handles `&&`, `;`, newlines, `||` and pipelines (`pipeline` holds its `command` nodes) without a list of operators.
  - `FOO=1 make test` puts the `variable_assignment` beside the `name` field of the `command` node, so the walk needs no strip of leading assignments. The fallback keeps the strip.
- **Unwrap one `uv run`.** When the word's base name is `uv`, and the first argument word is `run`, and the second argument word exists and does not start with `-`, the word becomes that second argument word. So `uv run pytest -q` and `cd /work/repo && uv run pytest -q` give `pytest`; `uv run --no-sync pytest -q` and `uv sync` keep `uv`. The unwrapped word takes the same `redact_text`, base name and list check.
- **Keep today's rule as the fallback.** `_first_word_class(command)` holds the current body: split on white space, remove leading `NAME=value` words, apply `redact_text` and the base name, then the list check. The change returns its result when the root node has `has_error`, when the parser is `None`, and when the tree holds no `command` node (for example `FOO=1` alone or an empty command).
- **Classify every word the same way.** A word becomes a class through `redact_text(word)`, `os.path.basename(...)` and membership in `SHELL_COMMAND_CLASSES`, else `other`. `./tool tests/secret_path` gives `tool`, which is not in the list, so the class is `other`; the argument text is never read into the result.

### Rejected alternatives

- **`shlex` of the standard library.** It tokenizes words but gives no commands of a list: `uv run python -c "import shlex; print(shlex.split('cd /work/repo; git status'))"` prints `['cd', '/work/repo;', 'git', 'status']`, so a `;` sticks to the word before it, and `shlex.split('cd /work/repo && pytest -q')` prints `['cd', '/work/repo', '&&', 'pytest', '-q']`, so a caller must recognise an open set of operator words and handle pipelines, newlines and subshells itself. The Bash grammar of `tree-sitter-bash` gives the command nodes directly.
- **Split the command text on `&&` and `;`.** The same text rules must then handle `|`, `||`, `&`, newlines, a quoted `;` inside an argument and `$(...)`; the parse tree already gives each `command` node, also inside a `pipeline` and a nested `list`.
- **Leave the class as the first word and exclude `cd` and `uv` in the alert rule.** The label still fails to name the command that ran, the issue forbids a change to the rule, and `_shell_outcome` at `tool_metrics.py:190` reads the same class for the exit-code-1 rule of `grep`, `rg`, `test` and `diff`, so `cd /work/repo && grep needle file` would still count an exit of 1 as an error.

## Risks / Trade-offs

- [The label set could grow] → Every word still falls to a member of `SHELL_COMMAND_CLASSES` or `other` (31 names and `other`, the 32 values that the comment at `tool_metrics.py:88-89` gives), the same closed set as before; the list is not changed.
- [The series move] → Calls that had the class `cd` or `uv` now count under another class of the same list. That is the purpose of the change; the rule and its limits stay as they are.
- [The parse costs time on each `shell` call] → One parse of a short string through a parser built once per process; the parser is built lazily, so a run that calls no shell pays nothing.
- [A command that the grammar cannot parse] → The root node reports `has_error`, and the change returns the first-word class as before.

## Migration Plan

None. The project is pre-1.0, and the label value changes with no stored state to move. `docs/TELEMETRY.md` is generated again from the instrument description in the same pull request.

## Open Questions

None.
