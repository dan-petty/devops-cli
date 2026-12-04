# Proposal: #8189

## Why

`devops docs check` reports a line of a hand-written document as stale when the line names the delivered issue and any sentence of that line holds a pending cue. A paragraph of `docs/ROADMAP_WORKFLOW.md` is one line, so a cue in another sentence of the paragraph gives a false finding. The change folder of #8177 put `(#8177)` at the end of one sentence of line 400 of that document, and another sentence of the same line held `until` about a stopped item. The check gave `docs/ROADMAP_WORKFLOW.md:400` and exit code 1, and four checks of that pull request failed for this one cause. The finding named no issue and no cue.

## What Changes

- The check splits each line of a document into sentences and tests each pending cue only against the sentence that names the delivered issue.
- A finding holds the path, the line, the issue number and the cue, for example `#8177 with "until"`.
- The rule "Drop the Pending Cue of a Delivered Issue" in `CONTRIBUTING.md` names the sentence that holds the issue, and the text of a finding.
- A finding is a line of output of `devops docs check`, which the `docs` row of `devops ci` runs, so the change carries a spec delta for `docs-reference-checks`.
- The change fits one pull request.

## Capabilities

### Modified Capabilities

- `docs-reference-checks`: Delivered issue named as open

## Impact

- Code: `src/devops_cli/docs/stale_issue.py`
- Tests: `tests/docs/test_docs_stale_issue.py`
- Documents: `CONTRIBUTING.md`
- A finding of the stale issue check names the issue and the cue, so a reader repairs the sentence that the finding names.
- No new dependency, no new command and no new option.

## Feasibility

- The probes state, word for word: The path `src/devops_cli/docs/stale_issue.py` is a file of the staging commit. The path `tests/docs/test_docs_stale_issue.py` is a file of the staging commit. The path `CONTRIBUTING.md` is a file of the staging commit. The path `docs/ROADMAP_WORKFLOW.md` is a file of the staging commit.
- The premise holds at the base commit: `src/devops_cli/docs/stale_issue.py:70:def _stale_lines(text: str, delivered: set[int]) -> list[int]:` calls `_has_pending_cue(line, issue)` with the whole line, and `src/devops_cli/docs/stale_issue.py:65:re.search(cue.replace(_ISSUE_PLACEHOLDER, str(issue)), line, re.IGNORECASE) is not None` searches a cue anywhere on that line.
- This run ran `uv run python` against that module, and `_stale_lines("The plan landed (#8177). The row stays until a person stops it.", {8177})` gave `[1]`: the cue `until` of the second sentence gives a finding for the issue of the first sentence.
- This run measured the document: `docs/ROADMAP_WORKFLOW.md` has 391 lines, 9 of them longer than 1,000 characters, and the longest has 3,581 characters. Line 400 of the issue does not exist at this commit, so this run cannot read that line; the reproduction above carries the premise.
- This run split the two longest lines, of 3,581 and 3,481 characters, with the `re` splitter that the change adds, `(?<=[.!?])\s+(?=[^a-z\s])`, and they gave 27 and 21 sentences, so the cue test reads one sentence and not a paragraph.
- The cases of `tests/docs/test_docs_stale_issue.py` pin the old text and change with it: `tests/docs/test_docs_stale_issue.py:36:assert check_stale_issue_cues(tmp_path, [_ACTIVE]) == ["docs/TESTING.md:1"]`, `tests/docs/test_docs_stale_issue.py:45:assert check_stale_issue_cues(tmp_path, [_ARCHIVED]) == ["k8s/README.md:2"]` and `tests/docs/test_docs_stale_issue.py:201:assert (ok, [error for error in errors if "docs/TESTING.md:1" in error]) == (`.
- The finding reaches the command through `src/devops_cli/docs/generator.py:1761:check_stale_issue_cues(self.root_dir, added_change_folder_paths(self.root_dir))`, and the `docs` row of `devops ci` runs `src/devops_cli/commands/ci.py:957:cmd=["uv", "run", "devops", "docs", "check"],`.
- The rule that the change corrects is `CONTRIBUTING.md:173:- **Drop the Pending Cue of a Delivered Issue**`, which says that a pending cue is a phrase on the line that names the issue.
- First checks against the real system: `uv run devops ci test tests/docs/test_docs_stale_issue.py` on the branch, then `uv run devops docs check` in the checkout, then `uv run devops ci --check --only docs` on a branch that adds the change folder of an issue whose number a document line names in one sentence and whose cue sits in another.
- This run ran `uv run devops docs check` in the checkout, and it printed `✓ All documentation files are up to date.`, so the check reads no document as stale today and the new cases of group 1 carry the premise.

## Existing Tool Considered

No open, maintained tool covers the need. The alternatives check of the issue gives pySBD (https://github.com/nipunsadvilkar/pySBD, MIT, last activity 2024-08-20) the verdict `partly`: it covers sentence boundary detection, and it lacks the pending-cue test, the issue-number test and the markdown finding. It is not maintained, and the standard library `re` module that `src/devops_cli/docs/stale_issue.py` imports already gives the split. The cost of the own code is about 4k tokens and 1 hour for the splitter, and about 10k tokens and 2 hours for the cue test, the issue-number test and the finding text, so the change is about 14k tokens and 3 hours to build, keep and fix. The change deletes no internal code: `_stale_lines` and `check_stale_issue_cues` keep their names and their callers.

This change builds its own tool.

## Dependencies

None.
