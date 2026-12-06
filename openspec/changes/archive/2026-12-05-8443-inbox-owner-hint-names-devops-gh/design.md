# Design

## Context

`read_inbox` (`src/devops_cli/roadmap/inbox.py:544`) holds the repository of the run in its parameter `repo` and gives it to each line builder that prints a command (`:565-576`). `_owner_lines` (`:435`) is the one builder that takes no repository, and its message holds the answer in double quotes. See `proposal.md` for why that line is wrong.

## Decisions

- **The answer goes in a file.** The hint names `--body-file <file>`: the shell reads no character of the file, so each backtick of the answer stays text. `devops gh issue comment` passes `--body-file` to `gh`, and `gh` writes the content of the file as the comment (`src/devops_cli/commands/gh.py:1470-1489`). The placeholder `<file>` matches the `<answer>` placeholder that the line uses now.
- **The repository is a parameter of `_owner_lines`.** `_owner_lines(items, repo, now)` takes it in the position that `_duplicate_flag_lines(items, repo, now)` (`src/devops_cli/roadmap/inbox.py:402`) and `_blocked_lines(items, repo, now)` (`:247`) use, and the caller at `:573` passes the `repo` that `read_inbox` already holds. The message then formats with `number=` and `repo=`, as the `blocked` and `duplicate_flag` messages do (`:212`, `:419`).
- **The test asserts the whole line.** The test at `tests/roadmap/test_roadmap_inbox.py:762` asserts the whole bare line today, so the new assertion is the whole new line, with `--repo {REPO}`, which fails if the bare form returns. It also asserts that the line holds no `--body` option with a quoted answer. It does not assert that the line holds no text `--body`, because the option `--body-file` holds that text.
- **A second test reads two repositories.** One `read_inbox` reads one repository (`src/devops_cli/roadmap/inbox.py:544-547`), so the scenario of the second line comes from two runs: the test reads the inbox of `example/one` and the inbox of `example/two`, each store with one owner item, and asserts the `--repo` of each line. A second store takes the same labels file and labels as the `store` fixture (`tests/roadmap/test_roadmap_inbox.py:42-49`), so the read finds no missing label line.
- **The test proves the fix on the merge base.** The test function changes, so `Fail-to-Pass Check` replays it: on the merge base it compares the old bare line with the new expected line and fails, and on the head it passes. The command is `uv run devops test fail-to-pass --base origin/main`.
- **The document names the command and the file.** `docs/roadmap/inbox.md:31` gives the new command and says that the answer comes from a file, so a person who reads the document and not the terminal sees the same step. The line resolves against the live command tree, which `uv run devops docs check` checks.

## Rejected alternatives

- **Keep `--body` and wrap the answer in single quotes.** A shell keeps a backtick inside single quotes as text, so the deploy of #3903 would not run. It is rejected because an answer that holds a single quote ends the quoting, and the person must then escape it by hand, and because the answer stays one command line whose length a shell limits.
- **`--body-file -` from standard input.** The person writes a heredoc, `devops gh issue comment <number> --repo <owner/name> --body-file - <<'EOF'`, and the quotes of the delimiter are what keeps a backtick as text: a heredoc written without them runs the code spans of the answer again. A path to a file holds no such trap, and it is fewer steps.
- **Read the repository from the item.** `Item` holds no repository field (`src/devops_cli/roadmap/stores/store.py:594-637`). The repository is the argument that opens the store, `get_roadmap_store(repo, ...)` (`:1736`), and the parameter `repo` of `read_inbox` (`src/devops_cli/roadmap/inbox.py:547`). A line that read it from the item would need a new field on `Item` and the read that fills it, and the clear hints beside it take the repository from the caller.
- **Add a second test and keep the assertion of the bare line.** The old assertion (`tests/roadmap/test_roadmap_inbox.py:762`) would then assert a line that the code no longer prints, so it would fail for the reason that it exists to prevent.

## Risks

- **A person who answers from a terminal that cannot write a file.** The step becomes two commands: write the file, then comment. The alternative keeps the answer on the command line, which is the fault that this change removes, and `--body` stays an option of `devops gh issue comment` for a caller who wants it.
- **A stale copy of the old hint in a log or a comment.** This change edits the message and the document, and it edits no comment on GitHub, so an old comment keeps the old text. The acceptance criterion greps the message source and `docs/roadmap`, where no old form stays.
