# Tasks

## 1. Fingerprint one bot-filed item from its login, masked title and first stable key

Kind: behavior. Reads: `src/devops_cli/roadmap/consolidate_shortlist.py`, `src/devops_cli/roadmap/trust.py`, `src/devops_cli/roadmap/body_hash.py`, `src/devops_cli/github/defect_classifier.py`, `src/devops_cli/roadmap/refine/refine.py`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`. Changes: `src/devops_cli/roadmap/consolidate_shortlist.py`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`.
Adds: `_FINGERPRINT_VERSION`, `_NUMBER_TOKEN`, `_KEY_TOKEN`, `_key_values`, `_masked_title`, `_first_stable_key`, `fingerprint_of`

- [x] 1.1 `test_two_bot_items_of_one_rule_share_one_fingerprint` and `test_a_person_filed_item_gets_no_fingerprint` in `tests/roadmap/test_roadmap_consolidate_shortlist.py`, for the scenarios Two items of one bot family, One Trivy rule in two files and A person files a matching item
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` fails on the base
- [x] 1.2 Add `_FINGERPRINT_VERSION`, `_NUMBER_TOKEN`, `_KEY_TOKEN`, `_key_values`, `_masked_title`, `_first_stable_key` and `fingerprint_of` to `src/devops_cli/roadmap/consolidate_shortlist.py`. `fingerprint_of` returns None when `is_bot_filed` refuses the item, or when the body names no key. Else it returns `hash_text` of the version, the filer login, the masked title and the first stable key, joined with the unit separator. `_key_values` reads each key value of the body in order: the rule line, the alert number of the code-scanning heading, the path line, and the sorted set of hardening surfaces that `match_hardening_surface` gives for the cited paths. `_first_stable_key` returns the first of them. `_masked_title` replaces each key value that the title holds with `_KEY_TOKEN`, then each run of digits with `_NUMBER_TOKEN`, so two titles that differ only by their paths and their numbers give one template. Extend the `issue` helper of `tests/roadmap/test_roadmap_consolidate_shortlist.py` with a `title` argument and an `author` argument, and keep no author as the default so the current tests change nothing. The test writes two `github-actions[bot]` items whose titles hold one rule id and two different paths, and asserts one fingerprint for the pair
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` passes

## 2. Give no fingerprint to a split part or to a tracker

Kind: behavior. Reads: `src/devops_cli/roadmap/consolidate_shortlist.py`, `src/devops_cli/roadmap/stores/store.py`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`. Changes: `src/devops_cli/roadmap/consolidate_shortlist.py`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`.
Adds: `_is_split_part`

- [x] 2.1 `test_a_split_part_and_a_tracker_get_no_fingerprint` in `tests/roadmap/test_roadmap_consolidate_shortlist.py`, for the scenarios Two split siblings and A tracker with sub-issues
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` fails on the base
- [x] 2.2 Return None from `fingerprint_of` in `src/devops_cli/roadmap/consolidate_shortlist.py` when `sub_issues` is above zero, or when a line of the body matches the split labels of `_RELATION`. Add `_is_split_part` for that check. Extend the `issue` helper of `tests/roadmap/test_roadmap_consolidate_shortlist.py` with a `sub_issues` argument, and write the test with two bot-filed items that both say Split from #1234 and one bot-filed item with two sub-issues, and assert that none of them gets a fingerprint
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` passes

## 3. Add the FINGERPRINT signal and its evidence to the shortlists

Kind: behavior. Reads: `src/devops_cli/roadmap/consolidate_shortlist.py`, `src/devops_cli/config/defaults.py`, `src/devops_cli/roadmap/stores/store.py`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`. Changes: `src/devops_cli/roadmap/consolidate_shortlist.py`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`.
Adds: `FINGERPRINT`, `_fingerprints`

- [x] 3.1 `test_seventeen_hardening_items_share_one_fingerprint_and_survive_the_citation_cut` for the scenario Family below the citation cut, and `test_a_shared_path_puts_each_issue_on_the_shortlist_of_the_other`, which cites `src/devops_cli/roadmap/stores/store.py` in both bodies, for the scenario A shared path, in `tests/roadmap/test_roadmap_consolidate_shortlist.py`
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` fails on the base
- [x] 3.2 Add `FINGERPRINT` as the first member of `Signal` in `src/devops_cli/roadmap/consolidate_shortlist.py`, so the strength map gives it the highest value. Add `_fingerprints`, which maps each item number to its digest. In the shortlist function, append one evidence with the `FINGERPRINT` signal for each other item of the same digest. Name the fingerprint as the fourth and strongest signal in the module docstring, which no citation cut reads. The test writes seventeen bot-filed items whose titles differ only by a number and whose bodies cite the same hardening surfaces, and asserts that every member of the anchor carries the `FINGERPRINT` evidence and that no member carries the `PATH` signal, so the family survives the value-8 cut with no count of its own
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` passes

## 4. Keep every member of a fingerprint family above the member cap

Kind: behavior. Reads: `src/devops_cli/roadmap/consolidate_shortlist.py`, `src/devops_cli/config/defaults.py`, `docs/roadmap/consolidate.md`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`. Changes: `src/devops_cli/roadmap/consolidate_shortlist.py`, `docs/roadmap/consolidate.md`, `tests/roadmap/test_roadmap_consolidate_shortlist.py`.
Adds: `_with_the_family`

- [x] 4.1 `test_a_fingerprint_family_stays_above_the_member_cap` in `tests/roadmap/test_roadmap_consolidate_shortlist.py`, for the scenarios Seventeen hardening-audit bodies and A family of seventeen: the anchor holds the other sixteen fingerprint members and the ten cited items without a fingerprint
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` fails on the base
- [x] 4.2 Add `_with_the_family` to `src/devops_cli/roadmap/consolidate_shortlist.py` and call it in the shortlist function in place of the slice at `members[:DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS]`. It keeps every member whose evidence holds the `FINGERPRINT` signal, then the strongest `DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS` of the others. The test in `tests/roadmap/test_roadmap_consolidate_shortlist.py` numbers seventeen bot-filed items 1 to 17 with one fingerprint and ten person-filed items 18 to 27, and the anchor cites one path of each person-filed item, so each of the ten joins by a shared path and the embedding rank adds no new member. It asserts the sixteen fingerprint members and the ten others
  - Verification: `$ uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py` passes
- [x] 4.3 Edit `docs/roadmap/consolidate.md` to name the bot fingerprint as the fourth shortlist signal, the strongest one, and to say that no common-citation cut and no member cap removes a family. Update `tests/roadmap/test_roadmap_limit_classes.py`
  - Verification: `$ uv run devops ci docs` passes

## Criteria

- Group 4: The 17 hardening bodies give one family.
- Group 2: Two split siblings give no family.
- Group 1: A person-filed item gets no fingerprint.
- Group 4: The current shortlist tests pass.

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
