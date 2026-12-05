# Proposal: #8443

## Why

Issue #8443: `devops roadmap inbox` prints the owner answer as `gh issue comment <number> --body "<answer>"` (`src/devops_cli/lang/en/messages.py:4705`). AGENTS.md rule 7 forbids bare `gh`, a shell runs each backtick span of an answer that sits in double quotes, and the command names no repository, so it acts on the repository of the current directory. The owner comment of 2026-11-14 20:33 UTC on #3903 shows the result: the answer held the code span `devops k8s deploy-stack --stack devops`, and the shell ran that deploy, so the comment holds the output of a Secret push and of the apply of the ConfigMap `devops-cli-config` in place of the span.

## What Changes

- The `owner` entry of `inbox_clears` in `src/devops_cli/lang/en/messages.py:4705` prints `devops gh issue comment {number} --repo {repo} --body-file <file>`. It holds no `--body` option with a quoted answer, so a shell runs no code span of the answer.
- `_owner_lines` of `src/devops_cli/roadmap/inbox.py:435` gains the `repo` parameter that the clear hints beside it take (`:247`, `:402`), and its one caller, `read_inbox` at `:573`, passes the repository of the run.
- `tests/roadmap/test_roadmap_inbox.py:731-765` asserts the new line, that the line holds `--repo` with the repository of the inbox, and that no `--body` option with a quoted answer stays. The test function changes, so `Fail-to-Pass Check` replays it against the merge base, where it fails.
- `docs/roadmap/inbox.md:31` names the same command, with the repository and the file that holds the answer.
- One spec delta, in the existing capability `roadmap-inbox`: it MODIFIES the requirement "The inbox lists each open owner question". The change alters a message that a consumer observes, so it carries a delta.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The change adds no capability.

### Modified Capabilities

- `roadmap-inbox`: the requirement "The inbox lists each open owner question" now names the command `devops gh issue comment <number> --repo <owner/name> --body-file <file>`, and a second scenario states that each line names the repository of its own inbox.

## Impact

- After the merge, a person or an agent who copies the owner hint runs `devops gh` with the repository of the item, and a backtick in the answer stays text, because the shell reads the answer from a file.
- No command, option, setting, metric or read changes. `devops roadmap inbox --kind owner` prints the same number of lines, in the same order, and reads no more from GitHub.
- The hints of the other classes stay as they are, and `devops gh issue comment` already takes `--repo` and `--body-file` (`src/devops_cli/commands/gh.py:1470-1489`).
- No dependency, image or workflow changes.

## Feasibility

Read on 2026-12-05 against `origin/main` at `3f33963a6`, with `openspec 2.3.0`. The line numbers of the issue come from `84f760c48`; the numbers below are those of this checkout, where the same text sits.

- The hint text: the key `owner` of `inbox_clears` (`src/devops_cli/lang/en/messages.py:4646-4707`) holds the line at `:4705`, which reads `Answer it in a comment on #{number}:` and then a code span with the bare command `gh issue comment {number} --body "<answer>"`.
- The format call: `src/devops_cli/roadmap/inbox.py:452` is `texts.inbox_clears["owner"].format(number=item.number)`, inside `_owner_lines` (`:435`), whose only caller is `read_inbox` (`:573`). The clear hints beside it take the repository of the run: `_blocked_lines` (`:247`) and `_duplicate_flag_lines` (`:402`) have the parameter `repo`.
- The test: `tests/roadmap/test_roadmap_inbox.py:762` asserts the bare line, in `test_an_open_owner_question_has_one_line_with_the_question_and_the_command` (`:731-765`).
- The document: `docs/roadmap/inbox.md:31` names the bare command.
- The command of the new hint exists and takes both options: `src/devops_cli/commands/gh.py:1468-1489` declares `devops gh issue comment <number>` with `--body`/`-b`, `--body-file`/`-F`, `--repo`/`-R` and `--dry-run`, and hands the body to `post_github_comment`.
- The new document line resolves against the live command tree: a probe of the plan run passed the new sentence to `collect_markdown_argv_references` of `src/devops_cli/docs/markdown_argv_collector.py`, which returned one reference with the tokens `gh issue comment <<number>> --repo <<owner/name>> --body-file <<file>>`, and `describe_unresolved_references` returned no line.
- The set that the issue names is the lines that hold a backtick directly before `gh issue comment`, and the census of the issue is that grep: `git grep -n -P '(?<!devops )gh issue comment' -- src/devops_cli/lang docs/roadmap` prints 2 lines, `src/devops_cli/lang/en/messages.py:4705` and `docs/roadmap/inbox.md:31`. Both are files of this change and both lines are removed, so the command prints no line after the fix. No other file under `src/devops_cli/lang` or `docs/roadmap` holds the text, and `git grep -n -F 'gh issue comment' -- tests/roadmap` prints the one line of the test above.
- The inbox of a repository that holds one open owner question prints one line today: `read_inbox` builds it in `_owner_lines` from the job record keys `owner_question.hash` and `owner_question.answer` (`:443-452`), and the test above renders it.

## Existing Tool Considered

`devops gh issue comment` of this repository covers the need. It runs `gh` through the paced `run_gh` session and takes `--body-file`, so `gh` reads the answer from a file and writes each backtick as text. The alternatives check of the issue body returned the verdict `none` on 2026-12-04: no open library prints a shell-safe comment hint, and the searches of that check found none. The change builds no hint printer and adds no quoting helper, so it deletes no internal code: it edits one message string, one format call, one test and one document line. A change that built a shell-quoting helper instead would state about 3,000 tokens and 30 minutes to write it, keep it and fix it for each answer form that a shell treats another way, against one message string here; and `shlex.quote` would keep the whole answer on the command line, which is the fault that this change removes.
