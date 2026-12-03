# Design

## Decisions

### Supersede or amend ADR 0021: the review of the options

The rule: `docs/adr/README.md:69` says "After the third amendment of a record, or when its body contradicts the code, the next change supersedes the record." `docs/adr/README.md:3` says that each record holds one decision, and `docs/adr/README.md:75` limits a new record to 1,000 words and sends tables and caps to documents and settings.

| Option | Rule | Source | Verdict |
| :--- | :--- | :--- | :--- |
| A. Three records that each amend ADR 0021, as the three items say | README:69 | ADR 0021 front matter `amended-by: ["0023"]`, and its Status History: #4792, #5056, #5061, the owner decision in #5974, and 13 lines "Fact out of date" | Rejected: ADR 0021 has five amendments, and its body contradicts the code (`due_steps` starts the fix Jobs with no due mark; #8040 removed tier 1 of `fix-checks`). |
| B. One new record that supersedes ADR 0021 and holds all three decisions | README:3, README:67, README:75 | ADR 0021 has 7,981 words, 18 rejected options and 8 rules of section 3 | Rejected: the three decisions, their options and the rules that stay in force do not fit in 1,000 words, and one record would hold three decisions. |
| C. Supersede ADR 0021 with one record now, and amend that record with two more records | README:69 | The same pull request | Rejected: the first record would hold due marks that the third record removes, and it would have two amendments on its first day. |
| D. Three records, one decision each, that supersede ADR 0021 together | README:3, README:66, README:67 | The index row of ADR 0003: "superseded by 0017, 0021" | Chosen: each record restates the rules and the rejected options of ADR 0021 in its topic. |

Option D splits ADR 0021 by topic:

- ADR 0047 (#5245): section 3 (the shared state and its rules), section 4 (the request budget), the replicas of the router, and the rejected options about the store, the locks, the window and the token.
- ADR 0048 (#5246): section 5 limits as settings, section 8 rules 5 and 7 (the row modes and the order of the limits), and the deadline margin of a unit.
- ADR 0049 (#5502): sections 1, 2 and 8 (the router, the units, the steps and the verdicts), section 6 (the cold start), the trigger transport, and the rejected options about the engine and the triggers.
- The tables of section 2 and section 8 go to `docs/roadmap/jobs.md` and to the specs of the rows. Section 7 (the step order) already moved to tracker #4517.

### The amendments of the other records

- ADR 0023 has one amendment (ADR 0025). ADR 0047 and ADR 0048 bring it to three, which README:69 allows. ADR 0049 does not amend ADR 0023: ADR 0047 carries the change of its section 4 (no due mark for the brain tasks), because Valkey holds the due marks of that section. The next change of ADR 0023 must supersede it.
- ADR 0025 has no amendment. ADR 0048 is the first.
- ADR 0009 has one amendment (ADR 0021). ADR 0049 is the second: the router creates a unit and sets no due mark.
- ADR 0022 is not changed. It has three amendments (ADR 0023, #4792 and #5061), so a fourth change must supersede it. Its section 7 already says "Branch names do not change", which matches decision D2 of #5482. The links of #4617 exist: ADR 0022 line 159 links ADR 0021, and the line of 2026-11-12 in ADR 0021 links ADR 0022.

### Facts where the source and the items disagree

- #5502 asks for "the per-pod request budget until #4563". #5497, which built that budget, closed as not planned on 2026-11-30 (#6519). ADR 0047 says instead that the implement and stage Jobs left before the shared window, and that #4563 moves them into it.
- #5246 asks for a code issue that moves the fix-plan constants (`constants.py:3791-3793`) into `RoadmapFixPlanConfig`. #5440 already moved `head_attempts` and `revisions`. #8237 moves the last two values: the wait between attempts and the free evictions.
- #5246 asks for a test that each inner default is less than its outer default. The validators of `src/devops_cli/config/settings.py` refuse an inner limit above its outer limit at each settings load, the defaults included, and `tests/config/test_roadmap_job_limit_settings.py:130` tests the refusal. The change adds no test.
- #5245 lists #5243 as a dependency. #5243 supersedes ADR 0005 and changes `SECURITY.md`. It shares no record with this change. README:93 asks that record pull requests merge one at a time, because each merge changes `adr_hash`. The order of two records with no shared text does not change the count of `adr_hash` changes, so #5243 is a merge-order preference, not a blocker.

### Row modes and USD ceilings under the owner direction of 2026-12-03

The items say that a person sets mode `on` and that only the owner raises a USD ceiling. The owner direction of 2026-12-03 asks for an agent step with a measurable limit and a review in place of a task that only a person does. ADR 0048 writes both as agent steps: an agent proposes mode `on` when the plan log of 30 or more runs reaches band 80 or better, and a change of a USD ceiling is a pull request with the spend for each success and the eval band. The merge of a person stays the gate, because only a person merges a pull request of devops-cli.

### What the change does not touch

- The comments in `k8s/devops/configmap.yaml`, `k8s/devops/configmap-sandbox.yaml` and `k8s/devops/valkey-roadmap/` keep their citation of ADR 0021. An edit of those files changes the generated ConfigMaps, and Argo CD then restarts the pods for a comment. The citation test reads only `src/`, `tests/` and `.github/`.
- The specs under `openspec/specs/` keep their citations: a spec changes only through a delta, and the citations name where a requirement came from.

## Rejected alternatives

- **Three amending records (option A)**: rejected, because `docs/adr/README.md:69` refuses a fourth amendment, and ADR 0021 already has five (`amended-by: ["0023"]` plus #4792, #5056, #5061 and #5974 in its Status History).
- **One superseding record for the three items (option B)**: rejected, because ADR 0021 holds 7,981 words and 18 rejected options, and `docs/adr/README.md:75` limits a record to 1,000 words.
- **A superseding record that two more records amend (option C)**: rejected, because the first record would state due marks that ADR 0049 removes in the same pull request.
- **Wait for #5243 before this pull request**: rejected, because #5243 changes only ADR 0005 and `SECURITY.md`, and it has no pull request.
