# Design

## Decisions

- **Read the cue in the sentence that names the issue**: `_stale_lines` splits each line with the pattern `(?<=[.!?])\s+(?=[^a-z\s])`, and tests each cue only against the sentence that holds the issue number. The module `src/devops_cli/docs/stale_issue.py` already holds the reference that gives those numbers: `_ISSUE_REFERENCE: Final = re.compile(r"#(\d+)\b")`. The split needs a sentence end and a whitespace, so `v0.279.4` and `docs/TESTING.md` stay whole, and a next word in lowercase keeps `e.g. the` whole.
- **Name the issue and the cue in the finding**: `check_stale_issue_cues` prefixes the relative path and the line number, then the text `#<issue> with "<cue>"` of each finding, so the reader sees `#8177 with "until"` and repairs the sentence that holds both.
- **Keep the seven cue patterns of `STALE_ISSUE_PENDING_CUES`**: the finding shows a cue without its `\b` anchors and with `#<issue>` in place of `{issue}`, so `tracked in #{issue}` reads `tracked in #1847` and a reader copies the cue as the document holds it.
- **Give one finding for each sentence and issue**: the issue numbers come from `_ISSUE_REFERENCE.finditer` in the order of the sentence, and a repeated number in one sentence gives one finding, so the order of the findings is the order of the file and a test asserts the list.
- **Keep the scan, the git diff and the command unchanged**: `_delivered_issues`, `added_change_folder_paths` and the `docs` row keep their contract, so the change touches the cue test and the finding text only.
- **Add no dependency**: the standard library `re` gives the sentence boundary, and `pyproject.toml` gains no line.

## Rejected alternatives

- **Keep the cue test on the full line**: the run of this plan gave `[1]` for the line `The plan landed (#8177). The row stays until a person stops it.`, and that finding is the defect that the pull request of #8177 hit on line 400 of `docs/ROADMAP_WORKFLOW.md`.
- **Use pySBD for the sentence boundary**: the alternatives check of the issue gives its last activity as 2024-08-20 and lists no pending-cue test, no issue-number test and no markdown finding, so it adds a dependency and leaves the work of the change undone.
- **Keep the finding text `path:line`**: it names no issue and no cue, and `tests/docs/test_docs_stale_issue.py:36:assert check_stale_issue_cues(tmp_path, [_ACTIVE]) == ["docs/TESTING.md:1"]` shows the text that a reader cannot act on.
- **Split the line on every `.`**: a version such as `v0.279.4` and a module path such as `docs/TESTING.md` would then cut a sentence in two, and the cue of the second half would be read against a wrong sentence; the `\s+` of the pattern keeps them whole.
- **Add a test that reads the rule of `CONTRIBUTING.md`**: open issue #7564 asks to replace the scenarios that read a document with a proof of behavior, and a test of prose fails on a wording change; the document group changes the rule and `uv run devops ci docs` proves the document set.
