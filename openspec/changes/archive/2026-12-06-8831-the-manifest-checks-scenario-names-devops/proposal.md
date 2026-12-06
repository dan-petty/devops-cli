# Proposal

## Why

#8831 reports that the scenario "The manifest checks" of `openspec/specs/roadmap-service-deployment/spec.md:132` names `uv run devops ci --check --only k8s,kube-linter`, and that #8578 deleted the `devops ci` command. #8785 brought the line back, because it copied the scenario from an older text. A reader who follows the scenario runs a command that the CLI does not hold.

## What Changes

- The scenario "The manifest checks" of the requirement "The Service rolls with a surge release" of `roadmap-service-deployment` names the two pre-commit hooks again: `uv run pre-commit run kubeconform --hook-stage manual --all-files && uv run pre-commit run kube-linter --hook-stage manual --all-files`. That is the line that #8578 wrote in `39cc9ed87`.
- The delta restates the whole requirement, its description and both of its scenarios, "The manifest checks" and "A release of the Service". `openspec archive` replaces a modified requirement with the text of the delta, so a delta that held one scenario would drop the other one.
- The living spec changes only through `openspec archive`, which the pull request that closes #8831 runs as its last commit (ADR 0010, `CONTEXT.md:20`). No file under `openspec/specs/` is edited by hand.
- No archived change folder changes, `openspec/changes/archive/2026-12-06-8461-replace-app-webhook-reads/` included. That folder keeps the line at `specs/roadmap-service-deployment/spec.md:7` as the record of the change as it was archived, and `devops pr check-readiness` refuses a pull request that writes it (Feasibility).

The change carries a spec delta and sets no `skip_specs`: the artifact that changes is the living specification of a capability, and only a spec delta carries text into it. `skip_specs: true` would archive the folder and write nothing, so the line would stay. No `devops` command, option or message changes, no manifest changes, and the change adds no line of code. The change fits one pull request.

## Capabilities

### New Capabilities

None. The capability `roadmap-service-deployment` exists at `openspec/specs/roadmap-service-deployment/spec.md`.

### Modified Capabilities

- `roadmap-service-deployment`: the scenario "The manifest checks" of the requirement "The Service rolls with a surge release" names the two pre-commit hooks in place of the deleted `devops ci` command.

## Impact

- `openspec/specs/roadmap-service-deployment/spec.md:128-137`, written by the archive of this change.
- The folder `openspec/changes/8831-the-manifest-checks-scenario-names-devops/`, which the archive moves to `openspec/changes/archive/<date>-8831-the-manifest-checks-scenario-names-devops/`.
- No file under `src/`, `tests/`, `k8s/` or `.github/` changes, so no test, no generated document and no check run changes.

## Feasibility

The premise holds against the tree and against OpenSpec 2.3.0, the version that `package-lock.json:68` pins and that `npm exec --offline -- openspec --version` prints.

- The line is there, and git shows the two commits. `git log -L132,132:openspec/specs/roadmap-service-deployment/spec.md` prints `39cc9ed87 refactor(ci): delete the devops ci command (#8578)`, which changed the pre-commit line to `uv run devops ci --check --only k8s,kube-linter`, and `885019f10 docs(service): replace 401 App webhook reads (#8461) (#8785)`, which changed it back.
- The two hooks exist, and only at the stage `manual`: `.pre-commit-config.yaml:286-293` holds `kube-linter` and `:298-305` holds `kubeconform`. Both read the render of `k8s/devops` with `pass_filenames: false` (`:291`, `:303`), so each command needs `--hook-stage manual --all-files`.
- The archive writes the result. In a copy of the tree at `HEAD`, the delta of this change passed `npm exec --offline -- openspec validate --all --strict` (`Totals: 485 passed, 0 failed`), and `npm exec --offline -- openspec archive 8831-the-manifest-checks-scenario-names-devops --yes` printed `~ 1 modified` and `Change '8831-the-manifest-checks-scenario-names-devops' archived as '2026-12-06-8831-the-manifest-checks-scenario-names-devops'`. The scenario then named the two commands, both scenarios stayed, `npm exec --offline -- openspec validate --archived` passed, and `grep -c 'devops ci' openspec/specs/roadmap-service-deployment/spec.md` printed 0.
- The second sentence of the issue fails. The archived delta of `2026-12-06-8461-replace-app-webhook-reads` keeps the line, but the repository refuses a repair there: `_is_a_record_of_another_change` (`src/devops_cli/roadmap/grounding.py:301-311`) reads a path under `openspec/changes/archive/` that is not the archived folder of an issue that the pull request closes, and `writes_only_its_own_record` (`:314-337`) is in `GROUNDING_RULES` (`:341-352`). So `devops pr check-readiness` blocks the pull request that closes #8831 with the message of `MESSAGES.pr.grounding_record_written` (`src/devops_cli/lang/en/messages.py:2050-2053`), which names `openspec/changes/archive/<date>-8831-<slug>/` as the one folder of the archive that the pull request may write. ADR 0010 (`:123`) classes `openspec/changes/**/*.md` as the record that is not name-checked. The change plans no compensating work: the design records the decision, and the folder keeps the line as it was archived.
- The set that the issue names, counted: `grep -rn 'devops ci' openspec/specs/` prints 3 lines, at `agent-instructions/spec.md:221`, `tag-gateway-budgets/spec.md:27` and `roadmap-service-deployment/spec.md:132`, and `grep -rn 'devops ci' openspec/changes/archive/2026-12-06-8461-replace-app-webhook-reads/` prints 1 line, at `specs/roadmap-service-deployment/spec.md:7`. This change repairs the one line that the issue names. It leaves the other two, and the design records why.

## Existing Tool Considered

OpenSpec (Fission-AI/OpenSpec, https://github.com/Fission-AI/OpenSpec, MIT, 2.3.0) covers the need, and the change builds nothing. The alternatives check of 2026-12-06 in the issue body gives the verdict `in-use`: the repository already runs the tool, its change folder holds a MODIFIED requirement with scenario blocks, `openspec validate --strict` checks the folder, and `openspec archive` writes the living spec from the delta. Its reason names the one gap: no tool checks whether a spec names an existing command, so a person corrects the WHEN line. This change supplies that line, and the repository's own wrapper `src/devops_cli/openspec/archive.py` runs the archive and the validation that write and prove the spec. The change deletes no internal code and adds none.
