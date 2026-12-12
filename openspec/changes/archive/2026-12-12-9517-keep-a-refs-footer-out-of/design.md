# Design

## Context

`proposal.md` gives the defect and the evidence. Three facts of this tree shape the approach:

- The body rules of a pull request live in `src/devops_cli/roadmap/pull_form.py`, which reads no file and makes no request. The plan form check (`plan_body_problems`, `pull_form.py:217`) is the model of a rule there.
- The readiness gate reads the body of a pull request once, in `_judge_grounding` of `src/devops_cli/github/merge_readiness.py:546`, and it applies only where the base commit holds `openspec/changes/`. It adds `BlockerKind.GROUNDING` blockers for the rules of `roadmap/grounding.py`, and it adds the plan body blockers from `plan_blockers` (`grounding.py:378`).
- The requirement "Readiness judges no form of a delivery body" of `openspec/specs/pr-merge-readiness/spec.md:400` says that no blocker judges the text of a delivery body, and `tests/github/test_merge_readiness.py:198` holds that behavior. The change narrows it to one exception, so the requirement and that test change with the code.

## Goals / Non-Goals

**Goals:**

- One pure rule refuses a `Refs #` footer line of the final paragraph of a body.
- `devops pr check-readiness` refuses a body that holds one, for a plan and for a delivery, before the merge.
- The guide tells an author the form that does not close an issue.

**Non-Goals:**

- No change of `devops pr create`, of `build_body`, of `build_plan_body` or of `plan_body_problems`. `CONTRIBUTING.md:187` records that `devops pr create` checks no title and no body of a delivery.
- No rule outside the grounding gate. A repository whose base holds no `openspec/changes/` gets no blocker from this change, as it gets none of the other body rules of the gate.
- No change of `release-please-config.json` and no change of the release pull request. release-please writes the reference, and its configuration holds no key for it (`proposal.md`, Feasibility).

## Decisions

1. **The rule is a pure function of the body, `refs_footer_problems(body) -> list[str]`, in `pull_form.py`.** It returns one problem for each line of the final paragraph whose stripped text matches `refs\s+#[0-9]` with `re.IGNORECASE`. It sits after `plan_body_problems`, and the two module-level names `_REFS_FOOTER` (the pattern) and `_PARAGRAPH_BREAK` (`re.compile(r"\n[ \t]*\n")`) sit beside `_CLOSING_REFERENCE` (`pull_form.py:72`). A private helper `_final_paragraph(body)` gives the last block of `body.strip()` split at `_PARAGRAPH_BREAK`, so a body with no blank line is one paragraph, which is its own final paragraph. The rule reads ASCII digits only, like the marker lines (`pull_form.py:68`).

   `Refs: #123` is no match: the rule refuses what the evidence shows release-please reads, and no case of the tree shows a colon in that line. A `Refs #<n>` line with no digit is no match, because GitHub links no other digit.

2. **The problem text is `MESSAGES.pr.form_refs_footer`, and it is also the blocker text.** The message takes `{line}` and names the closing reference that release-please writes and the fix: name the issue in a sentence, with no `Refs #` footer line. It sits after `form_template_text` (`src/devops_cli/lang/en/messages.py:1956`). Readiness blocks each problem text unchanged, so the rule has one message and no wrapper, and the pure function has a caller in production, not only a test. A readiness blocker that does not name the pull request number has a precedent: `pre_merge_steps` (`messages.py:2123`) names its change folder instead.

3. **The blocker is added in `_judge_grounding`, after the `applies` check and before the plan branch.** The body is read once into a local `body`, the plan branch uses that local in place of its own `pr_data.get("body")` read, and each problem becomes `verdict.block(BlockerKind.GROUNDING, text)`. The import of `refs_footer_problems` joins the block at the top of `merge_readiness.py`, which already loads `roadmap/grounding.py` and through it `pull_form.py`, so the startup of `devops pr --help` does not change. A plan pull request therefore gets the rule as a delivery does: one guard for every body of the gate, and the plan branch already returns before the item rules. `BlockerKind.GROUNDING` needs no other code: `devops pr ready` prints a non-check blocker as a warning and `devops pr monitor` exits 2 with it.

4. **The requirement "Readiness judges no form of a delivery body" is narrowed, not removed.** It keeps its header and its scenario "A short body", whose body `x` holds no `Refs #` line, so `tests/github/test_merge_readiness.py:198` keeps its assertion. Its docstring names the one exception, and a second test next to it proves the exception.

## Rejected alternatives

- **Refuse every `Refs #` line of the body.** `git show -s --format=%B d004ff9` holds `Refs #8884, #9380` in a paragraph above the last one, and `CHANGELOG.md:269` holds only `closes [#9392](...)` for that commit. A line outside the final paragraph gives no reference, so the wider rule refuses safe prose that the guide recommends.
- **Refuse only the first line of the final paragraph.** `CHANGELOG.md:405` holds `closes [#9270] [#9286] [#8889] [#9311]` for 3c567d7, whose final paragraph is `Closes #9270` and three `Refs #` lines. A `Refs #` line that is not the first line of the paragraph gives a reference too.
- **Refuse a `Refs #` line only when no closing keyword comes before it in the paragraph.** The same line `CHANGELOG.md:405` shows that a `Refs #` line after `Closes #9270` still writes the reference list, so a delivery would depend on GitHub's choice of the first number of that list, which is the mechanism that kept #8889 open at release 0.324.4 and let it close at 0.336.3.
- **Refuse the line in `devops pr create`.** `CONTRIBUTING.md:187` records that `devops pr create` checks no title and no body of a delivery, and `tests/commands/test_pr_form_check.py:143` holds that a delivery opens whatever its body is. The command reads the body of a plan only, at `src/devops_cli/commands/pr.py:1304`, and a plan check there would refuse a plan body that the plan form accepts today.
- **Set an option in `release-please-config.json`.** The file holds the keys `release-type`, `include-v-in-tag`, `include-component-in-tag`, `bump-minor-pre-major`, `always-update`, `draft`, `force-tag-creation`, `changelog-sections` and `packages`, and none of them renders a reference.
- **Add a `BlockerKind` of its own.** The rule holds which issues the merge closes, which is what `BlockerKind.GROUNDING` means. A new kind would carry the same exit codes in `devops pr monitor` and `devops pr ready`, which treat every kind but `CHECK_FAILURE_KINDS` alike, for no gain.
- **Return the offending lines from a second function and format the blocker in the gate.** That leaves `refs_footer_problems` with a test as its only caller, which is the zombie code that `CONTRIBUTING.md` forbids.

## Risks / Trade-offs

- **A false positive on a body that holds a harmless footer.** → The message names the fix and the safe form, the guide states the rule, and the body needs no other change. A `Refs #` line in an earlier paragraph stays allowed.
- **An open pull request gets a new blocker at its next readiness check.** → The blocker names the line and the fix, and the author moves the reference into a sentence.
- **The rule reaches no repository whose base holds no `openspec/changes/`.** → Recorded as a non-goal; the defect of the issue is in this repository, where every delivery pull request passes the gate.
