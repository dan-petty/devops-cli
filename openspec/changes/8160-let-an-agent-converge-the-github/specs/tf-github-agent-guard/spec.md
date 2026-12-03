## ADDED Requirements

### Requirement: Converge command stops unless the checkout and the services are right
`devops tf converge <root>` SHALL run on `tf/github/dan-petty` only, for a person and for an agent. It SHALL run from a checkout of dan-petty/infra on branch `main` whose HEAD is `origin/main` and whose tree holds no change and no untracked file. It SHALL exit 1 and name the failed condition, before any write, when the root, the origin, the branch, the HEAD, the tree, the GitHub token or the reach of the namespace `tofu-state` fails.

#### Scenario: A condition fails
- **WHEN** the checkout is on another branch, behind or ahead of `origin/main`, dirty, of another origin, or the root is another folder
- **THEN** the command exits 1 naming the condition, and no request writes to GitHub and no `tofu` command runs

#### Scenario: A dry run
- **WHEN** a person or an agent runs `devops tf converge tf/github/dan-petty --dry-run`
- **THEN** the command checks the checkout with local git reads, prints the requests of a run, and makes no request and starts no `tofu` command

### Requirement: Converge command applies only a checked plan of its own run
The command SHALL run in order: the move of `code_quality` and `code_coverage` from the ruleset `main` to the ruleset `quality` of each repository of `repositories.yaml`, `tofu init`, `tofu plan -out` of a file that the run makes, a check of the plan counts, `tofu apply` of that file, and a drift check that finds no difference. The apply SHALL start only after the counts check passed. The counts SHALL be 0 to add, 0 to destroy, and a change only of the ruleset `main` of `danielpetty.com`.

#### Scenario: An agent converges the root from a clean main
- **WHEN** an agent runs `devops tf converge tf/github/dan-petty` on a clean checkout of `main` at `origin/main`, and the plan holds only imports
- **THEN** the run creates `quality` before it writes `main` for each repository whose `main` holds a moved rule, runs `init`, `plan`, `show`, `apply` of the plan file of the plan step and the drift check in that order, and exits 0

#### Scenario: The plan holds another count
- **WHEN** the plan holds an add, a destroy, a replace, or a change of a resource other than the ruleset `main` of `danielpetty.com`
- **THEN** the command exits 1 naming the resources, and `tofu apply` does not run

#### Scenario: A second run
- **WHEN** every repository already holds `quality` and a `main` with no moved rule
- **THEN** the move writes nothing to GitHub

### Requirement: Converge command keeps the generic refusals
`devops tf apply`, `devops tf destroy` and `devops gh api` SHALL keep their refusal for an agent. The REST calls of the move SHALL use the GitHub session inside the converge command.

#### Scenario: The generic guards stay
- **WHEN** an agent runs `devops gh api` with `PUT repos/o/r/rulesets/1`, or `devops tf apply` on `tf/github/dan-petty`
- **THEN** each command refuses as before
