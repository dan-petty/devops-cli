# Design

See `proposal.md` for why the line changes and for the evidence that it came back.

## Context

- The living spec holds the requirement "The Service rolls with a surge release" at `openspec/specs/roadmap-service-deployment/spec.md:128-137`, with the scenarios "The manifest checks" (`:131-133`) and "A release of the Service" (`:135-137`).
- `openspec archive` replaces a modified requirement with the requirement block of the delta, and it moves the change folder to `openspec/changes/archive/<date>-<change>/`.
- Only the pull request that closes a change writes `openspec/specs/` and `openspec/changes/archive/`, and only for that change (ADR 0010:17, `CONTEXT.md:20`). `devops pr check-readiness` enforces it in `writes_only_its_own_record` (`src/devops_cli/roadmap/grounding.py:314-337`).

## Decisions

- **The delta restates the whole requirement, with both scenarios.** Archive replaces the requirement with the delta text, so a delta that held only "The manifest checks" would drop "A release of the Service". The probe archived the two-scenario delta and printed `~ 1 modified`: the description, both scenarios and every other requirement of the file stayed.
- **The WHEN line names the two hooks of the stage `manual`, with `--all-files`.** `kube-linter` (`.pre-commit-config.yaml:286-293`) and `kubeconform` (`:298-305`) set `stages: [manual]`, so a run at the default stage selects neither, and both set `pass_filenames: false` (`:291`, `:303`), so each reads the render of `k8s/devops` and not the files of a commit. The line is the text of `39cc9ed87` (#8578), the commit that deleted the command, so the spec returns to the text of the change that removed it.
- **The living spec changes only through the archive of this change, in the pull request that closes #8831.** A hand edit of `openspec/specs/` carries no delta and no record, and `writes_only_its_own_record` refuses `openspec/specs/**` from a pull request that archives nothing (`src/devops_cli/roadmap/grounding.py:301-311`). The archive runs as the last commit of the pull request that closes the issue, as `openspec/config.yaml` tells an implement run to do.
- **The archived delta of `2026-12-06-8461-replace-app-webhook-reads` keeps its line.** The issue asks to repair it "if that file keeps the old line", and it does (`openspec/changes/archive/2026-12-06-8461-replace-app-webhook-reads/specs/roadmap-service-deployment/spec.md:7`). The repository refuses that edit: `_is_a_record_of_another_change` (`src/devops_cli/roadmap/grounding.py:301-311`) is True for a path under `openspec/changes/archive/` of an issue that the pull request does not close, and `writes_only_its_own_record` (`:314-337`) is in `GROUNDING_RULES` (`:341-352`), so `devops pr check-readiness` blocks the pull request. ADR 0010 (`:123`) classes `openspec/changes/**/*.md` as the record that keeps what the change said, and the living spec is the corrected record. The design plans no compensating work for it.
- **No new check scans `openspec/specs/` for a command that the CLI no longer holds.** Two lines keep the name after this change (`agent-instructions/spec.md:221`, `tag-gateway-budgets/spec.md:27`), so such a check would fail every pull request until a change of each of those capabilities repairs its requirement. ADR 0010 (`:123`) records the reason the specs are not name-checked: readiness refuses a spec write from a pull request that closes no change, so the check would fail a pull request that cannot repair the line.
- **`openspec/specs/tag-gateway-budgets/spec.md:27` keeps its line.** That line is in a requirement of another capability, and the issue names the scenario "The manifest checks" of `roadmap-service-deployment` only. Its WHEN line names `uv run devops ci --check --only docs` beside a pytest command, so the command that replaces the deleted one is a decision of that requirement. A later change that modifies it repairs it (ADR 0010:123).

## Rejected alternatives

- **Edit `openspec/specs/roadmap-service-deployment/spec.md:132` by hand.** It leaves no delta and no record, and `writes_only_its_own_record` (`src/devops_cli/roadmap/grounding.py:314-337`) refuses `openspec/specs/**` from a pull request that archives no change. The check is in `GROUNDING_RULES` (`:341-352`).
- **Edit the archived delta of `2026-12-06-8461-replace-app-webhook-reads` in the same pull request.** `writes_only_its_own_record` blocks it with `MESSAGES.pr.grounding_record_written` (`src/devops_cli/lang/en/messages.py:2050-2053`), which allows only `openspec/changes/archive/<date>-8831-<slug>/` for a pull request that closes #8831. It would also rewrite the record of a merged change.
- **A delta that names only the scenario "The manifest checks".** Archive would write the requirement from that delta alone, and the scenario "A release of the Service" would leave the living spec. The probe of the two-scenario delta printed `~ 1 modified` and kept both.
- **`skip_specs: true` in `.openspec.yaml`.** `archive_commands` (`src/devops_cli/openspec/archive.py:35-44`) passes `--skip-specs` when the folder sets it, so the archive would write no text into `openspec/specs/` and the line would stay.
- **The WHEN line `uv run devops k8s lint k8s/devops`.** That is the entry of the `kube-linter` hook (`.pre-commit-config.yaml:288`), so the scenario would name one row of the two and would lose `kubeconform`.
- **The WHEN line of the current text, `uv run devops ci --check --only k8s,kube-linter`.** The command is absent: `uv run devops ci --help` exits 2 with `No such command`, because #8578 deleted it.
- **Repair `openspec/specs/tag-gateway-budgets/spec.md:27` in this change.** It widens the item past the one scenario that the issue names, and its replacement command needs its own decision and review.

## Risks

- A later change that modifies this requirement and restates it from an older text can bring the line back, as #8785 did. The scenario names the hook ids of `.pre-commit-config.yaml`, so a review of that delta catches a name that the file does not hold.
- A person who renames or removes the hook `kubeconform` or `kube-linter` leaves the old name in the spec until a change modifies the requirement (ADR 0010:123). The same review catches it.

## Open questions

None. The two questions that the issue leaves open, the archived folder and the second spec line, are decided above with the evidence that decides them.
