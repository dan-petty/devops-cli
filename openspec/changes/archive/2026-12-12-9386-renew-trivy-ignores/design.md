# Design

## Decisions
- Renew the 4 entries to 2027-03-12, the date of the owner decision that an agent recorded on 2026-12-12 in #9386. The owner can name another date in #9386. This is 90 days, one quarterly review. None of the 4 findings has a planned fix.
- Keep the `id` and the `paths` of each entry. An entry hides the finding only for its own files, so a new manifest with the same finding still fails.
- Add `owner decision 2026-12-12 on #9386: renew to 2027-03-12` at the end of each `statement`. `SECURITY.md` says that the `statement` names the decision of the owner for a date past the agent limit. The first `#<number>` of each statement stays the old tracking issue, so `devops scan report` names the same issue as before.
- Put each `statement` in single quotes. A plain YAML scalar stops at ` #`, and ` #9386` is in the new text. No statement holds a single quote, so the quotes need no escape.

## Rejected alternatives
- Delete the 3 ended entries and dismiss alerts 1449 and 1470 to 1473 as `won't fix`: the owner chose a renewal with a date in the comment of 2026-12-12 on #9386, not a dismissal.
- Add `docker.io` to `.trivy/data/ksv0125.yaml` and delete the KSV-0125 entry: the owner renewed the entry. A value in the check data trusts each image from `docker.io` for all manifests, and `SECURITY.md` (Check data) gives each new value to the owner.
- Keep plain scalars and write the decision with no ` #`: the old KSV-0125 statement `(#4409, #5348)` already lost its text after `(#4409,`. The output of `yaml.safe_load` of the file on `origin/main` shows this cut.
- Add a test that reads `.trivyignore.yaml`: `openspec/config.yaml` (specs) allows no test that asserts a value of a config file. The scan commands of `tasks.md` are the proof.
