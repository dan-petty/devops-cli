# Tasks

## 1. The rule of a Refs footer line

Kind: behavior. Reads: `src/devops_cli/roadmap/pull_form.py`, `src/devops_cli/lang/en/messages.py`, `tests/roadmap/test_roadmap_pull_form.py`. Changes: the same three files.

- [ ] 1.1 Write the failing tests of `refs_footer_problems` in `tests/roadmap/test_roadmap_pull_form.py`, in a section of their own, and import the function: a body whose final paragraph is the line `Refs #123` gives one problem that holds `Refs #123` and names the closing reference that release-please writes; the line `Refs #123` in a paragraph above the final one gives no problem; a final paragraph of `Closes #123` gives no problem; a final paragraph of `Refs #123` and `refs #456` gives two problems; a final paragraph of `Refs #<n>` gives no problem; a final paragraph of `References #123` gives no problem; and a body of one paragraph that is `Refs #123` gives one problem, because that paragraph is the final one
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py`
- [ ] 1.2 Add `_REFS_FOOTER` and `_PARAGRAPH_BREAK` beside `_CLOSING_REFERENCE` of `pull_form.py`, add `_final_paragraph` and `refs_footer_problems` after `plan_body_problems`, add `form_refs_footer` to `MESSAGES.pr` after `form_template_text`, and name the rule in the module docstring of `pull_form.py`. The pattern is `refs\s+#[0-9]` with `re.IGNORECASE`, read against the stripped text of each line of the final paragraph, and the message holds the line and the fix (design.md, Decisions 1 and 2)
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py`
- [ ] 1.3 Regenerate the documentation after the new message of `MESSAGES.pr`. The message is no part of the help of a command, so the command writes the same pages, and the group runs it because it changes a message under `src/devops_cli/lang/`
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 2. Readiness refuses the footer

Kind: behavior. Reads: `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/commands/pr.py`, `tests/github/test_merge_readiness.py`, `tests/commands/test_pr.py`. Changes: the same four files, and `docs/CLI_REFERENCE.md` through `devops docs generate`.

- [ ] 2.1 Write the failing tests. In `tests/github/test_merge_readiness.py`, name the one exception of the form of a delivery body in the docstring of `test_the_verdict_judges_no_form_of_a_delivery_body` and keep its assertion, add `test_the_verdict_blocks_a_refs_footer_of_the_final_paragraph` whose body is `_BODY` followed by a blank line and `Refs #8889`, and which asserts that `is_ready` is false and that the one `BlockerKind.GROUNDING` blocker holds `Refs #8889`, and add `test_a_plan_body_with_a_refs_footer_is_blocked` for `_PLAN_TITLE`, the body `Plans #3183` then a blank line and `Why and what.\nRefs #123`, and the files `_PLAN_FOLDER`, which asserts one blocker holding `Refs #123`. In `tests/commands/test_pr.py`, add two rows to the table of `test_check_readiness_prints_the_verdict_and_exits_on_it`: the body `_BODY` followed by a blank line and `Refs #8889` gives the exit status 1 and the line `Refs #8889`; the body `_BODY` preceded by `Refs #8889` and a blank line gives the exit status 0 and the success line
  - Verification: `$ uv run pytest -n 4 tests/github/test_merge_readiness.py tests/commands/test_pr.py`
- [ ] 2.2 Read the body of the pull request once into a local `body` in `_judge_grounding` of `src/devops_cli/github/merge_readiness.py`, add one `verdict.block(BlockerKind.GROUNDING, text)` for each text that `refs_footer_problems(body)` gives after the `applies` check and before the plan branch, and give that local to `plan_blockers` in place of its own read of `pr_data` (design.md, Decision 3)
  - Verification: `$ uv run pytest -n 4 tests/github/test_merge_readiness.py tests/commands/test_pr.py`
- [ ] 2.3 Name the rule in the docstring of `check_readiness` in `src/devops_cli/commands/pr.py` and regenerate the reference, because the help of a command is part of `docs/CLI_REFERENCE.md`. The message of 1.2 is no part of the help of a command, so this task writes the page that changes
  - Verification: `$ uv run devops docs generate && uv run devops docs check`

## 3. The contributing guide

Kind: documents. Reads: `CONTRIBUTING.md`. Changes: `CONTRIBUTING.md`.

- [ ] 3.1 In the bullet "The Body Is the Commit Message" of `CONTRIBUTING.md` (`:228`), replace the guidance "Name any other issue with no such keyword, for example `Refs #<n>`" with the rule that an author names an issue that the pull request does not deliver in a sentence of the body and never in a `Refs #` footer line of the final paragraph, because release-please writes that line as a closing reference in the release pull request, and say that `devops pr check-readiness` refuses such a line. Name no issue number in the sentence
  - Verification: `$ uv run devops docs check && uv run pre-commit run rumdl-check --hook-stage manual --files CONTRIBUTING.md`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9517-keep-a-refs-footer-out-of`.
- Pending an agent: after the merge, run `uv run pytest -n 4 tests/roadmap/test_roadmap_pull_form.py tests/github/test_merge_readiness.py tests/commands/test_pr.py` on `origin/main` and post the result line of that run in one comment on #9517. It must report the tests of the rule and no failure.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`), because the change alters paths under `src/`.
