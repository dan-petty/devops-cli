# Tasks

## 1. The owner hint names `devops gh`, the repository and a body file

Kind: behavior. Reads: `src/devops_cli/roadmap/inbox.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_inbox.py`. Changes: the two modules and the test file.

- [ ] 1.1 Change the assertion of `test_an_open_owner_question_has_one_line_with_the_question_and_the_command` in `tests/roadmap/test_roadmap_inbox.py` from the whole bare line to the whole new line, which reads `Answer it in a comment on #{number}:` and then a code span with `devops gh issue comment {number} --repo example/roadmap --body-file <file>`, and assert that the line holds no `--body "<answer>"` text. The run of this task fails, because the code still prints the bare line
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_inbox.py`
- [ ] 1.2 Add the test `test_each_owner_hint_names_the_repository_of_its_item` to `tests/roadmap/test_roadmap_inbox.py`: read the inbox of `example/one` and the inbox of `example/two` with `read_inbox`, since the `_read` helper of the file fixes `REPO`, each with a store that holds the labels file and the labels of the `store` fixture and one open item with an open owner question, and assert that the owner line of each inbox names `--repo` with the repository of that inbox
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_inbox.py`
- [ ] 1.3 Add the parameter `repo: str` to `_owner_lines` in `src/devops_cli/roadmap/inbox.py`, in the position that `_duplicate_flag_lines(items, repo, now)` takes it, format the clear with `number=item.number, repo=repo`, and pass `repo` at the call in `read_inbox`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_inbox.py`
- [ ] 1.4 Change the value of the key `owner` of `inbox_clears` in `src/devops_cli/lang/en/messages.py` to the text `Answer it in a comment on #{number}:` and then a code span with `devops gh issue comment {number} --repo {repo} --body-file <file>`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_inbox.py`
- [ ] 1.5 Regenerate the command documents with `uv run devops docs generate`, because this group changes a message under `src/devops_cli/lang/`, and commit the result
  - Verification: `$ uv run devops docs generate --check`

## 2. The inbox document names the new command

Kind: documents. Reads: `docs/roadmap/inbox.md`, `src/devops_cli/commands/gh.py`. Changes: `docs/roadmap/inbox.md`.

- [ ] 2.1 Change the owner sentence of `docs/roadmap/inbox.md:31` so that its clear command reads `devops gh issue comment <number> --repo <owner/name> --body-file <file>`, and so that the sentence says that the command names the repository of the item and reads the answer from a file
  - Verification: `$ git grep -n -F 'devops gh issue comment' -- docs/roadmap/inbox.md`
- [ ] 2.2 Confirm that the message source and the roadmap documents hold no bare `gh` hint, that is, no text `gh issue comment` that no `devops ` precedes
  - Verification: `$ ! git grep -n -P '(?<!devops )gh issue comment' -- src/devops_cli/lang docs/roadmap`

## Criteria

- Group 1: `uv run devops ci test tests/roadmap/test_roadmap_inbox.py` passes, so the owner line holds `devops gh issue comment`, the number, `--repo` with the repository of the inbox and `--body-file <file>`, and holds no `--body` option with a quoted answer.
- Group 1: `uv run devops ci fail-to-pass --base origin/main` passes and names `test_an_open_owner_question_has_one_line_with_the_question_and_the_command` or `test_each_owner_hint_names_the_repository_of_its_item` as a changed test that fails on the merge base.
- Group 2: `uv run devops ci docs` exits 0, so the new command line of `docs/roadmap/inbox.md` resolves against the live command tree.
- Groups 1 and 2: `make lint` exits 0.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
