# Design

## Decisions

- **One question for each requirement.** Which behavior of a command, a page, a function or a workflow does it state? When there is none, the requirement goes. Its Migration names the requirement or the check that covers the need.
- **The events of the CI workflow stay.** "No schedule trigger" says when CI runs, so a person can see it in the list of the runs. The new requirement states the three events that start the workflow. It is in `check-definitions`, because `ci-freshness` is about the command `devops telemetry freshness`.
- **The decision record is stated for mode `shadow` only.** Mode `on` writes no decision record: `JevIntakeModel` holds no `ResolverChain`.
- **The scan for a copied Python minor stays.** It finds a literal that a new Python minor would make wrong. Only the names of the deleted constants go from its pattern.
- **The Purpose is edited in the living specification.** `openspec archive` 2.4.2 ignores the Purpose of a delta when the specification exists (`dist/core/specs-apply.js`).

## Rejected alternatives

- **RENAMED with a new text for each requirement.** Eight of the nine state no behavior, so no text can stay.
- **A check that refuses such a requirement.** #12203 excludes it. The rules for `specs` in `openspec/config.yaml` already forbid the scenario, and a search for the word "removed" also finds correct requirements, such as "Orphaned command page deletion" of `docs-cli-reference`.
- **Keep the scenario on the agreement of each field.** The test `test_agreement_counts_agree_and_differ_for_each_field` in `tests/roadmap/intake/test_roadmap_intake_jev_shadow.py` asserts one count with the resolver `model`, and no count for a field.
