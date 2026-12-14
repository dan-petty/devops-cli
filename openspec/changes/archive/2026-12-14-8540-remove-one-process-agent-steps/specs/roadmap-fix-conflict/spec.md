## MODIFIED Requirements

### Requirement: The step runs on the phases prepare, agent and publish
With `--confirm`, the step SHALL take `--phase prepare|agent|publish` and `--work` (#8540). In a runner, `--confirm` with no `--phase` or with `--phase all` SHALL exit 2 with a parser usage error. `prepare` SHALL admit the round, clone the head branch plainly (`clone_branch`), and record `onto` and the judged head. The agent phase SHALL make no GitHub call. `publish` SHALL push the patch as one commit of the bot on `onto` from a new repository, with a lease on the judged head, and only a result that holds a commit past the default branch.

#### Scenario: A setting that tier 1 writes changes no push
- **WHEN** in a runner Job, tier 1 writes a `pre-push` hook, `remote.origin.pushurl`, `remote.origin.receivepack`, a `url.<base>.insteadOf` rule, or a `reference-transaction` hook that refuses an update of a remote-tracking ref into the clone
- **THEN** the round ends `resolved`, the push goes to the repository on GitHub, and no program that tier 1 wrote runs

#### Scenario: No commit past the default branch
- **WHEN** tier 1 takes the default branch for each change of the pull request
- **THEN** the round fails with `The rebase left no commit past the tip of the default branch`, and the head branch does not change

#### Scenario: A merge of the default branch is no commit of a person
- **WHEN** the bot merged the default branch into the head branch
- **THEN** the authors of the pull request leave out the clean merge (`person_authors`), and the plan names the conflict

#### Scenario: The three phases on one run folder
- **WHEN** `prepare`, `agent` and `publish` run one after the other on one run folder for a conflict of a generated document
- **THEN** the agent phase makes no GitHub call, and `publish` returns `resolved` with the pushed head and one round

#### Scenario: A claim after a stop of the agent
- **WHEN** the agent phase stops on a conflict that no rule settles, and a person then claims the item
- **THEN** `publish` returns `stopped` with the reason of the agent

#### Scenario: A phase with no run folder
- **WHEN** the command runs `--phase agent` or `--phase publish` with `--confirm` and no `--work`
- **THEN** the command exits 1
