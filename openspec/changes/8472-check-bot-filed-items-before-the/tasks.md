# Tasks

## 1. The alternatives selection takes a trusted bot item

Kind: behavior. Reads: `src/devops_cli/roadmap/alternatives.py`, `src/devops_cli/roadmap/trust.py`, `tests/roadmap/test_roadmap_trust.py`, `tests/support/roadmap_trust.py`. Changes: `src/devops_cli/roadmap/alternatives.py`, `tests/roadmap/test_roadmap_trust.py`.

- [ ] 1.1 Count the open items that wait at `refine.next_step` `alternatives` with no `refine.judge`, for each author login, and write the count in the pull request comment. The plan run cannot count them: the read-only snapshot cuts each body at 500 characters, and a cut body holds no job record.
  - Verification: `$ uv run devops gh issue list --repo dan-petty/devops-cli --state open --limit 1000 --json number,author,body --jq '[.[] | select((.body // "") | test("\"refine.next_step\": \"alternatives\"")) | select((.body // "") | test("\"refine.judge\":") | not)] | group_by(.author.login) | map({author: .[0].author.login, count: length})'`
- [ ] 1.2 In `tests/roadmap/test_roadmap_trust.py`, replace the test at line 341, which asserts that an edited body leaves an approved bot item out, with a test that an item of the Service App with no `refine.judge` is checked. Change the test at line 355 to state the new rule: the App item with no judge verdict, the approved App item, the item of `github-actions[bot]` and the item of a person are checked, and the item of `dependabot[bot]` and the item of an account with the association NONE are not. The new tests fail on the tree of this task and the other tests pass.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_trust.py`
- [ ] 1.3 Drop `is_approved(item)` from `_is_eligible` in `src/devops_cli/roadmap/alternatives.py:868-874` and drop the name `is_approved` from the import at `src/devops_cli/roadmap/alternatives.py:226`. Change no line of `src/devops_cli/roadmap/trust.py`, of the refine judge or of the stage and implement jobs.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_trust.py tests/roadmap/test_roadmap_alternatives.py`

## 2. Documents

Kind: other. Reads: `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`, `docs/ROADMAP_WORKFLOW.md`, `openspec/specs/roadmap-author-trust/spec.md`. Changes: `docs/roadmap/alternatives.md`, `docs/roadmap/refine.md`, `docs/ROADMAP_WORKFLOW.md`, `openspec/specs/roadmap-author-trust/spec.md`.

- [ ] 2.1 State the new rule in the sentence of `docs/roadmap/alternatives.md:181`, of `docs/roadmap/refine.md:64` and of `docs/ROADMAP_WORKFLOW.md:153`: a run takes a trusted bot item before the review of refine, and the review still sets Ready and still gates the stage and implement jobs. Each sentence holds the words `trusted bot item`.
  - Verification: `$ ! git grep -n -e "A run takes an item of a bot only with the approval of the review of refine" -e "The stage job, the implement job and the alternatives job take a bot item only with an approval that holds" -e "The stage, implement and alternatives jobs take such an Item only when it is" -- docs && git grep -q -F "trusted bot item" docs/roadmap/alternatives.md && git grep -q -F "trusted bot item" docs/roadmap/refine.md && git grep -q -F "trusted bot item" docs/ROADMAP_WORKFLOW.md`
- [ ] 2.2 Edit the Purpose of `openspec/specs/roadmap-author-trust/spec.md`, because `openspec archive` keeps a Purpose that exists: the approval of refine's review gates the stage and implement jobs, and the alternatives job takes a trusted bot item with no approval.
  - Verification: `$ npm exec --offline -- openspec validate --all --strict`

## 3. The gate of the repository

Kind: other. Reads: `CONTRIBUTING.md`. Changes: none.

- [ ] 3.1 Run the full lint gate over the changed tree and correct each finding. The hook `ast-grep scan` runs `timeout 10` over every tracked Python file in a manual run, so an exit code 124 there is the tool and not a finding: run `uv run --no-sync ast-grep scan --error=unused-suppression --error=no-suppress-all` with no time limit to see the findings.
  - Verification: `$ make lint`

## Workflow follow-up

- The interim unblock of #8090: `devops roadmap alternatives --item 8090 --confirm` checks the item now, whoever opened it, and the row checks it in the first pass after the release (`docs/commands/roadmap.md:87`).
- Pending a person: after the cluster runs a release holding this change, confirm that a round of the alternatives row records `alternatives.checked_at` on a bot-filed item such as #8090: `uv run devops gh issue view 8090 --repo dan-petty/devops-cli --json body --jq '.body | test("alternatives.checked_at")'` prints `true`. About 97 items have no check, and `roadmap.alternatives.first_pass_limit` 20 at about six rounds a day makes the first pass about a day.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
