# The plan check

`devops roadmap plan-check <pull-request>` checks a plan pull request that already exists. It is
step 3 of [the roadmap workflow](../ROADMAP_WORKFLOW.md). It reads the change folder at the head of
the pull request, runs the gates of the stage job with no model, and checks the pull request
itself.

## What it reads

The command runs in a checkout of the repository. It fetches `refs/pull/<number>/head` and reads
the change folder of that commit. The folder is the one named `<issue>-<slug>`, where `<issue>` is
the issue in the `Plans #<issue>` line of the body. A pull request with no such folder, or with
more than one, is a problem.

The GitHub client gives the title, the body, the base and the check runs. The command reads the
issue that the body plans, for its acceptance criteria and for the text of the item that the size
measure counts. The command takes the body of the issue with no record block of the jobs, as the
stage job reads it. It builds no model client.

The command makes a detached worktree of the head commit in a temporary folder and removes it when
the check ends. It reads the change folder from that worktree, with the end of each file as the
stage job wrote it, and it measures the groups on it. The files that the tasks name are the files of
the head commit, whatever the working tree of the checkout holds.

## What it checks

- The stage gates: `check_proposal` and `validate_change`. The command reports each problem with
  the file and the words of the stage job.
- The phrase of a declared pair (#4039): a code span that shares four consecutive words with a
  phrase that a `("<document>", "<phrase>")` pair declares in `tasks.md`, and differs from it, is a
  problem that names both spans and the file. The implementation must quote one phrase with one
  text, so a variant in `proposal.md`, `tasks.md` or a spec delta fails no phrase test later.
- The documents check (#7985): the form gate refuses the documents check of a toolchain preset
  which the default branch of the repository does not declare as the `verify` command of a group
  ([the documents check of a plan](stage.md#the-documents-check-of-a-plan)).
- The tests of a changed manifest (#3972): a plan that changes a YAML manifest under `k8s/` names
  each test file that references the manifest. A test file references a manifest when it holds the
  file name of the manifest and the name of its folder, because the test builds the path from those
  parts. The `paths` gate refuses the plan that leaves a test out and names the test, because the
  implement job cannot edit a test outside the `Changes:` list of its group.
- The test of a changed module (#3414): a behavior group that changes an existing Python module
  under `src/` names an existing test of that module. A test file is a test of a module when it
  imports the module, or a package whose `__init__.py` imports it, at any depth of the test
  (#4467). A test of another module that the plan changes, and that imports the module, is a test
  of it too. A test file that holds the name of the module in a string or a path is no test of it.
  A test file that the plan creates is no existing test. The `paths` gate refuses the group that
  names none of these tests and names the group, the module and the test. It names each such
  module of the group in one refusal (#5068), so that one repair adds every test. A test that
  the problem of one module asks for, and that is also a test of a later module, answers both.
  The command gives the gate no record of these tests, because it runs no search, so the stage job
  and [plan-recheck](plan-recheck.md) report this refusal, and this command does not.
- The read: the reader reports each change file that it cannot read, each task group that the
  model refuses, each criterion that the model refuses (such as `Group 0`) and each
  `Verification:` command that the implement step cannot run, as a `read` problem. It never ends in a traceback.
  The reader takes the kind of each task group from its `Kind:` line (#5205). A plan that the
  stage job wrote before that line existed has none, and a hand-written plan of that time may name
  a word that is no kind, such as `documentation`: the reader then reads a group whose first task
  fails on the base as `behavior` when it changes a path under `src/`, else as `manifest`, and
  each other group as `other`. The reader reads
  `## Unchanged references` of `design.md` into the references of the plan, which the gate of a
  moved module reads.
  The reader takes the `Adds:` line of a group into its `adds` field (#3453). The line names each
  identifier that a behavior group adds, each in a code span, such as ``Adds: `_delivery_title` ``.
  A group with no such line adds no identifier. The reader refuses a line that names an
  identifier outside a code span, or that holds no code span, as a `read` problem of `tasks.md`.
  The implement job reads the same line through `TaskGroup.added_names` for the premise check of
  a behavior group: it returns the item to New when the branch tip already defines a name of the
  line.
- The size of each task group (#3499): the command measures each group with `measure_groups`, the
  function of the stage job, on the tracked files of the head commit. The item and the files of the
  change folder are the shared text, as in the stage job. It reports a `group-over-budget` problem
  for a group above the setting `roadmap.stage.step_tokens`, and a `group-no-files` problem for a
  group that changes a file that exists and packs no file, because no code span in its tasks names
  one. A group that only creates files packs none by nature, and the command accepts it. The plan
  holds no estimate of the lines of a created file, so the command counts one line for each. For a
  group that creates files, its figure is lower than the stage figure by 32 tokens for each
  estimated line above the first. For any other group, the two figures are equal.
- The title: `docs(spec): plan #<issue> <summary>`, with at most `SUMMARY_MAX_CHARS`
  characters after the colon.
- The body: at most `BODY_MAX_CHARS` characters above the `Plans` line, one `Plans #<issue>` line,
  and no closing keyword before an issue reference.
- The check `Semantic PR title`: it must exist and it must pass.
- A `MODIFIED` requirement whose text in the base spec changed, or went, since the plan commit.
  For a requirement under the new name of a `RENAMED` entry, the command compares the base text
  under the old name, because the archive renames before it modifies.

A pull request that the implement job has taken over is the delivery of the item: its body closes
the issue and holds no `Plans #<issue>` line. The command does not judge a delivery, so it prints
no problem for such a pull request. A body that plans an issue keeps the rules of a plan, also
when it holds a closing keyword: that plan closes an issue when it merges.

## The job in CI

The job `Plan Check` of the workflow `.github/workflows/pr-checks.yml` runs the command for each plan
pull request of the Service. Its condition selects a pull request that the bot of the Service App
opened (`service.github_app.bot_login`) and whose title starts with `docs(spec): plan #` (or legacy `docs(openspec): plan #`). The
condition reads the author of the pull request, not the actor of the event. A job that its
condition skips reports Success, so the pull requests of a person, of another bot and of the
release pass.

The condition reads the title of the event, and the command reads the pull request when it runs.
The implement job takes the plan pull request over and rewrites its title and body to the form of a
delivery, so a run of that edit reads a pull request that is no longer a plan. The command reports
no problem for a pull request whose title and body hold neither the plan title nor the line
`Plans #<issue>`: the form of a plan no longer applies to it.

The job needs `Semantic PR title` and runs after it, also when it failed, because the command then
reports that check as a problem. The job holds the permissions `checks`, `contents` and
`pull-requests`, all read. It posts no status and makes no review. A new push gives a new run.

The job is advisory. It shows form problems of the plan in its check run. It is not the independent
review of the Service pull request, which runs outside this repository, and its pass does not mean
that the plan is vetted. Only a person can make `Plan Check` a required check, in the ruleset of
`main` ([ADR 0043](../adr/0043-required-checks-and-main-ruleset-gate-merges.md)).
Make it required after the plan reader gives no false alarm.

## Output and exit code

The command prints one line for each problem, with the path, the rule and the message. It prints
nothing when the plan has no problem. It exits 1 when it finds one problem or more, and 0 when it
finds none.

| Option | What it does |
| :--- | :--- |
| `--repo <owner/name>` | The repository. Without it, the origin of the checkout. |
| `--json` | Print a JSON array of objects with `path`, `rule` and `message`. |
| `--dry-run` | Make no request: print the reads that a run makes, with placeholders. |

## A new gate gives its result

A plan or a pull request that adds a gate to the stage job gives two results before it merges:

- The refusals of the gate over the merged plans. Run [plan-recheck](plan-recheck.md) in the checkout
  of the branch: `uv run devops roadmap plan-recheck --source . --branch HEAD`. The new gate has its
  own name in `ProposalGate`, so the report lists its refusals under that name, for the branch and
  for the default branch. A person marks each refusal as a hit or as a false refusal. A refusal on a
  merged plan is a case to review, and no tool proves it false.
- A replay of the defect that the gate cites. `uv run devops roadmap eval stage --replay` shows that
  the gate catches the defect.

`plan-recheck` judges less than the stage job: it gives the gates no premise probe, no open pull
request, no recorded search and no plan of another open item, and it measures no group. A gate that
needs one of these has no hits in `plan-recheck`. The rule of a changed manifest needs a search, and
the command runs it at the ref that it judges, so a manifest plan gets the same refusal there. [The
plan-recheck page](plan-recheck.md) lists the rest.

## The same rules before the push

The stage job runs the rules of this command that need no pull request before it pushes a plan
(#4725): the title, the body, the read, the stage gates and the size of each group.
`staged_problems` in `src/devops_cli/roadmap/plan_check.py` takes the change folder in memory
(`PlanFolder`) with the checkout of the staged commit, and the command calls the same functions on
the worktree of the head. A plan that these rules refuse goes back to the model as a gate return,
with the line that this command prints for each problem. So the job pushes no plan that `Plan
Check` refuses for these rules. Three rules need the pull request and run only here: the check
`Semantic PR title`, a base spec that moved after the plan commit, and an open issue that the plan
depends on. [The stage job page](stage.md) tells how the returns work.

## Where the rules are

[roadmap-plan-check](../../openspec/specs/roadmap-plan-check/spec.md) holds the requirements.
[The stage job page](stage.md) tells what the gates check at stage time.
