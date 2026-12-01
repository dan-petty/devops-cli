# Proposal

## Why

Item #4812 names a gap in the consolidate shortlists: they group open items by shared citations, links and embeddings, and no signal carries a family that one bot job filed. The seventeen hardening-audit items (#3515 to #3683) share one template and the same declared surfaces, and the value-8 common-citation cut drops the surfaces they share. The group row #4813 of the approved pipeline split reads these families, so the shortlists must name them with a fingerprint that survives the per-item numbers and the edits to a body.

## What Changes

- Add `_FINGERPRINT_VERSION`, `_NUMBER_TOKEN`, `_KEY_TOKEN`, `_key_values`, `_masked_title`, `_first_stable_key` and `fingerprint_of` to `src/devops_cli/roadmap/consolidate_shortlist.py`.
- Read each key value from the key lines of the body, `- Rule: <id>`, `- alert <n>: <url>` and `- Path: <path>`, and mask the ones that the title holds, so one alert rule over two files gives one template. One pass takes the longest value first, and the number mask covers an alert number.
- Hash the version, the filer login, the masked title and the first stable key with the project's existing `hash_text` helper, and keep the hex digest as the detail of the evidence.
- Read the first stable key in one order: the rule line, the alert line, the path line, or the set of declared hardening surfaces that the cited paths give.
- Give no fingerprint to a person-filed item, to an item with sub-issues, and to an item whose body says that it split from another item.
- Add `FINGERPRINT` as the first member of `Signal`, so the strength map makes it the strongest evidence, and put the family members on the shortlists.
- Keep every member of a fingerprint family above the cap of `DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS`, because the cap cuts only the members that share no fingerprint.
- Edit `docs/roadmap/consolidate.md` to name the bot fingerprint as the strongest shortlist signal.
- Carry the delta of the capability `roadmap-consolidate-shortlist`, because a consumer of the shortlists observes the new signal.
- The change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-consolidate-shortlist`: A bot family is found by its fingerprint, The hardening-audit items form one family, The common-citation cut does not apply to a fingerprint, A split part gets no fingerprint, A tracker gets no fingerprint, A person-filed item gets no fingerprint, The current shortlist tests pass, A shortlist is built from tools before any model call

## Impact

- Code: `src/devops_cli/roadmap/consolidate_shortlist.py`
- Documents: `docs/roadmap/consolidate.md`
- Tests: `tests/roadmap/test_roadmap_consolidate_shortlist.py`

## Feasibility

- The review finding of the plan check is corrected. The text of the added requirement A bot family is found by its fingerprint now holds 372 characters, under the bound of 500, and the mask rule moved into the scenario One Trivy rule in two files: the mask replaces each key value that the body names and the title holds, the rule id and the path included.
- The refine block of the issue says the mask replaces each value of the key, word for word: "replace each value of the first stable key that the body names and the title holds (the rule id, the alert id, the path) with `<key>`". The plan reads every key value from the body and masks each one in the title, so the two Trivy titles of different paths give one template and one fingerprint. The number mask replaces an alert id, so a count in a title that equals the alert number of one item does not move its template.
- The probe answers for the cited path, word for word: "The path `defaults.py` is no file at the root of the staging commit." and "No commit in the history deleted or renamed it." The probe names the candidate under the config package, which holds both bounds of this change: `src/devops_cli/config/defaults.py:981:DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS: int = 10` and `src/devops_cli/config/defaults.py:982:DEFAULT_ROADMAP_CONSOLIDATE_COMMON_CITATION: int = 8`.
- The probe answers for the other cited path, word for word: "The path `consolidate_shortlist.py` is no file at the root of the staging commit." and "No commit in the history deleted or renamed it." The candidate under the roadmap package holds the signal set, its strength map and the cap slice: `src/devops_cli/roadmap/consolidate_shortlist.py:class Signal`, `src/devops_cli/roadmap/consolidate_shortlist.py:66:_STRENGTH: Final[dict[Signal, int]] = {` and `src/devops_cli/roadmap/consolidate_shortlist.py:269:anchor=anchor, members=tuple(members[:DEFAULT_ROADMAP_CONSOLIDATE_MEMBERS])`.
- The common-citation cut reads the citation sets only: `src/devops_cli/roadmap/consolidate_shortlist.py:def _rare` drops a citation that more items than `DEFAULT_ROADMAP_CONSOLIDATE_COMMON_CITATION` cite, and a `FINGERPRINT` never comes from a citation.
- The shortlist leaves the anchor out and cuts the rest at the cap: `src/devops_cli/roadmap/consolidate_shortlist.py:249:others = [number for number in numbers if number != anchor]`. A test of a family of seventeen therefore asserts sixteen members at the anchor after the cap group.
- The bot rule is one function over the logins: `src/devops_cli/roadmap/trust.py:def is_bot_filed` compares the login with `src/devops_cli/roadmap/trust.py:def bot_logins`, which adds `github-actions[bot]`. The hardening items came from that bot: `openspec/changes/archive/2026-11-05-3502-jobs-trust-service-app-items/proposal.md:5:all hardening titles.`
- The digest needs no new hashing code: `src/devops_cli/roadmap/body_hash.py:def hash_text` returns the SHA-256 hex digest of the stripped text.
- The listing carries the fields of the exclusions: `src/devops_cli/roadmap/stores/store.py:780:author_login: str | None = None` and `src/devops_cli/roadmap/stores/store.py:786:sub_issues: int = 0`, so a filer and a tracker are read with no request.
- The surfaces are read through a public function: `src/devops_cli/github/defect_classifier.py:def match_hardening_surface` maps a path to its surface, and `src/devops_cli/github/defect_classifier.py:29:_HARDENING_SURFACES: Final[tuple[str, ...]] = (` holds the surfaces.
- ADR 0021 gives the selection: `docs/adr/0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md:147:- **Selection.** The open New and Ready items that a bot filed, with a fingerprint:`.
- The document to edit names the signals of today: `docs/roadmap/consolidate.md:9:It builds the shortlists of the open items with tools only`.
- The issue cites `alert_filer.py`, and the probe answers "The path `alert_filer.py` is no file of the staging commit. No commit in the history deleted or renamed it." The absence is a rule of the tree: `tests/commands/test_scan.py:219:def test_alert_filer_module_is_absent() -> None:`. The plan builds no alert filer and restores no line that it wrote.
- The key lines have the form of the issues that the removed alert filer wrote (`git show df5e19e0d^:src/devops_cli/security/alert_filer.py`): `- Rule: <id>`, `- Path: <path>` and `- alert <n>: <url>`. The summary of the refine context goes to a model and no issue body holds its heading, so the plan reads no key from that heading.
- Precondition of a call: `src/devops_cli/roadmap/trust.py:def is_bot_filed` calls `src/devops_cli/roadmap/trust.py:def bot_logins`, which reads the settings of the host. It needs no checkout, no client and no network.
- Precondition of a call: `src/devops_cli/roadmap/body_hash.py:def hash_text` and `src/devops_cli/github/defect_classifier.py:def match_hardening_surface` are pure functions of their arguments. They need no checkout, no client and no network.
- The plan introduces no program. Each verify runs `uv run devops ci test tests/roadmap/test_roadmap_consolidate_shortlist.py`, which uses `devops` and `pytest` from the runner image, with `readOnlyRootFilesystem: true` and `capabilities.drop: ALL`. It needs no network, no cluster and no scanner, so no failure class applies.
- The alternatives check of 2026-11-14 found no tool that derives a family fingerprint from a filer login, a masked title and a first stable key, or that feeds one to these shortlists.

## Existing Tool Considered

No open, maintained tool covers the need: the alternatives check of 2026-11-14 found only duplicate-issue and near-duplicate tools, and none derives a family fingerprint from a filer login, a number-masked title and a first stable key or feeds one to the consolidate shortlists. The change reuses `hash_text` and `is_bot_filed` and builds the signal. Cost to build, keep and fix: 40000 tokens and 1 hour.

## Dependencies

None.
