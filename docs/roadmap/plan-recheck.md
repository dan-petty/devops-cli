# The plan recheck

`devops roadmap plan-recheck` judges again each change folder that the default branch holds. A plan
is judged once, when the stage job writes it. A later gate can strand an old plan. A delivered plan
can stay Planned. The folder of a closed issue stays in every count. This command shows all three.
With [`--branches`](#the-open-plan-branches) it judges the plan of each open plan branch in place of
the default branch.

## What it reads

The command reads `origin/<default branch>` of the model clone, or of the clone that `--source`
names. It reads each folder `openspec/changes/<issue>-<slug>/`, the open issues, and the issue of
each folder that is not open. It calls no model and writes nothing to git or to GitHub. It writes
no file, unless you give [`--confirm`](#write-the-rewrite-with-confirm).

For each folder it runs the same checks as [plan-check](plan-check.md): the plan reader
(`read_change`), the stage gates (`check_gates`, the gates of `check_proposal`) and
`openspec validate --strict`.

## What the pass judges less than the job

The stage job judges a plan on the commit that it stages, with facts that the pass does not have.
A refusal of the pass is therefore a case to review, and a plan that the pass accepts can still
fail the job. The pass does not give these to the gates, and it does not run these checks:

- The premise probe. The job refuses a `feasibility` that quotes no line of the probe.
- The open pull requests. The job refuses a plan that omits an open pull request that changes a
  path the item cites. The pass reads no pull request.
- The recorded search. The job records the hits of each negative-search literal at the staged
  commit. The pass records no search, so the gate `search` judges only the created paths.
- The plans of the other open items. The job refuses a path that such a plan creates. The pass does
  not read them.
- The size of the groups. The job refuses a group above `roadmap.stage.step_tokens`. The pass
  measures no group.
- The secret scan of the plan files and the check of the staging title.
- The review of a model. The pass calls no model.

The pass judges a plan on the tree of the default branch, or on the tree of the branch that a person
names. The job judges it on the tree of the commit that it staged.

## The result of a folder

Each folder gets one result. The first rule that holds gives it.

| Result | Meaning |
| :--- | :--- |
| `cleanup` | The issue of the folder is closed. Run `openspec archive`, or delete the folder. |
| `delivered` | Every file that the plan marks `(new)` is on the default branch. The issue is not closed yet. |
| `new-plan` | The plan does not read, or it fails a gate or `openspec validate`, also after the rewrite. The first line below the folder is the first problem of the rewritten plan. |
| `rewrite` | The plan as it is fails the plan reader or lacks a file, and the mechanical rewrite fixes it. The lines below the folder are the edits. |
| `ok` | None of the above. The rewrite changes nothing. |

## The mechanical rewrite

Before it judges a plan, the command applies the rewrite to the files in memory. The rewrite works
on the task groups that `parse_task_groups` gives, and it edits by line number. It makes three
edits and no other:

- **A `Verification:` line.** A group with no marked command gets a line under its first task. A
  marked command is a code span of the line that starts with `$ `; the step reads no other code span
  as a command. The command comes from the plan: `uv run devops ci test` with the test files of the `Changes:` line of the
  group, or the documents check of the toolchain preset of the repository when the group changes only documents; a preset with no documents check gives such a group no line ([the documents check of a plan](stage.md#the-documents-check-of-a-plan)). A group of the kind
  `behavior` gets the `fails on the base` form, and any other group gets the `passes` form. The
  rewrite writes no command that the implement step refuses. A group that changes no test file and
  no document gets no line, because no text of the plan gives a command. The command does not guess.
- **A bare name for a sample path.** A path in a code span in the first line of a task changes to
  its file name when the tree lacks it, and no group lists it in `Reads:` or `Changes:` or marks it
  `(new)`. Such a path is a sample that a test writes at run time, and the paths gate refuses it.
  The rewrite finds the paths in the first line only. It then changes the same code span in every
  line of the task, but not in a `Verification:` line. The `Reads:`, `Changes:` and `Verification:`
  lines of a group stay as they are, because a person decides those. Two sample paths can have the
  same file name, and then the task names the same file twice. A person must look for this in the
  diff.
- **A `design.md` stub.** A folder with no `design.md` gets a stub that says the plan records no
  design decision.

Then the command judges the rewritten plan with the plan reader, the stage gates and
`openspec validate`. A plan gets `rewrite` only when the rewritten plan passes all three. A plan
that the rewrite does not fix stays `new-plan`, and its refusals come from the rewritten plan. The
counts of folders with no marked `Verification:` command and of folders that fail the plan reader still
describe the merged plan as it is.

## Write the rewrite with confirm

Without `--confirm` the command writes nothing. With `--confirm` it writes the changed files of each
`rewrite` folder of the default branch to the working tree of the checkout that `--source` names,
and it prints how many files it wrote. It makes no commit: a person reviews the diff and opens a
pull request. The option has these checks:

- It needs `--source`. The model clone belongs to the jobs, so the command never writes there.
- It does not combine with `--dry-run`.
- Every file must hold the text of the default branch, or not exist when the rewrite adds it. If a
  file differs, the command writes no file at all, and the error names the file.
- It writes the folders of the default branch only. With `--branch`, the folders of the branch get
  no write.
- With `--branches`, it writes no working tree. It rebases, rewrites, checks and pushes each open
  plan branch, as [The open plan branches](#the-open-plan-branches) says.

## A plan with no way forward

A merged plan that stays `new-plan` has no way forward. The implement job leaves its item out with
the reason `Its plan fails the stage check: <first problem>`, or with the reader error, and
`devops roadmap explain <issue>` prints that reason (#3393). The job does not use the label
`verdict/fix-plan`: it belongs to a plan pull request. A person plans the item again.

The command does not tell a sample path from a stale path in a `Reads:` or `Changes:` line. A path
that the tree lacks is a `new-plan` problem.

## The gate of a refusal

Each refusal of a `new-plan` folder prints with the name of its gate, in square brackets. The gate
`read` is a folder that the plan reader refuses. The gate `openspec` is a finding of
`openspec validate`. The other gates are the members of `ProposalGate`, the gates that
`check_proposal` runs:

| Gate | What it refuses |
| :--- | :--- |
| `spec-delta` | A spec delta that the plan needs and lacks, or that it does not need, or a bad requirement or capability. A requirement text over the 500 characters that the strict OpenSpec validation of a spec allows is a bad requirement (#4524). |
| `content` | A text that is too short or a placeholder, a `feasibility` that quotes no probe line, a task that names a message and changes no message file, and a plan that builds its own code and gives no cost. |
| `meta-text` | A `feasibility` line that names an earlier reply or that corrects the model, such as `The earlier reply was wrong`. The gate reads the phrases `earlier reply`, `previous reply`, `prior reply`, `this reply`, `the reply above`, `earlier answer`, `previous turn`, `I was wrong`, `I was mistaken`, `I apologize`, `let me correct` and `my earlier`, and it skips a fenced code block, a block quotation and an inline code span (#4111). |
| `citation` | A citation of a file that the staged commit does not hold as cited: a `path:line:text` line with other text when no other line or more than one other line holds the text, or a `path:def name` symbol that the file lacks. A line citation whose text is on exactly one other line has a stale line number: the gate accepts it as that line and counts it in the log line `The citation gate re-anchored <n> of <m> line citations.` (#4479). |
| `form` | A task text of one word, a `verify` command outside the project form, and a new test module outside the mirror directories. |
| `eval-replay` | A plan that changes the stage prompt or a module of the stage checks and holds no task that runs the replay and states the score before and after. |
| `paths` | A path that the tree lacks and that no group up to the one that names it creates, and a decision, a rejected alternative or a feasibility line that names an internal class in a code span gives another code span that holds text of that class at the staged commit, and a class that declares no base is read too. |
| `what-changes` | A path in a `What Changes` item that no group lists in `changes` or `creates`. |
| `move-prefix` | A move of a prefix that leaves a module of it out of `changes`. |
| `move-verify` | A move group whose `! git grep` literal names one module of the prefix. |
| `search` | A negative-search literal with no recorded hit, or that a created source path keeps. |
| `criteria` | An acceptance criterion of the issue that no entry of `criteria` holds. |
| `dependencies` | An open pull request that changes a cited path and that `dependencies` does not name. |
| `creates` | A path that the plan of another open item creates too. |

The replay of [the stage job](../ROADMAP_WORKFLOW.md#measure-the-stage-job) runs all of the gates
of `ProposalGate` as its one gate `paths`. So the names here are finer than the names of the replay.
The report ends with the number of refusals for each gate. A person who adds a gate adds a member
to `ProposalGate`, and the report then shows the hits of that gate under its name.

## The counts

A folder of a closed issue is in no count. The report prints these counts for the other folders:

- how many folders have no marked `Verification:` command, so the implement step requires no plan command;
- how many folders the plan reader refuses;
- the number of folders for each result.

## Compare a branch with the default branch

`--branch <ref>` takes a ref of the clone, such as `HEAD` or `origin/<branch>`. The command fetches
nothing for the ref. It reads each change folder of the ref on the tree of the ref, with the same
plan reader and the same gates, and it judges the default branch as it does without the option. It
calls no model. After the report of the default branch it prints:

- the number of folders on each side;
- the result of each folder of the branch, and the number of folders for each result;
- for each gate, the number of refusals on each side, and one line for each refusal. The line starts
  with `both` when the two sides hold the same refusal, or with the name of the side that holds it;
- the refusals that the branch adds, as `New refusals on <ref>`. A refusal is new when the default
  branch holds no refusal with the same folder, gate and message. Each one is marked as a
  `case to review`;
- the folders that the plan reader refuses on the branch, as `Not read on <ref>`.

A refusal that the branch adds is a case to review, not a proven false refusal. It can be a hit of
the gate or a false refusal. Only a person decides which. A folder that the reader refuses does not
stop the run. The comparison applies the rewrite to the folders of both sides. A gate fault that the
rewrite fixes shows as `rewrite`, not as a refusal that the branch adds.

Use the option in three ways:

- On a plan branch, `New refusals` lists what the plan adds.
- On a branch that moves or deletes a file, `New refusals` lists the merged plans that now name a
  file the branch lacks.
- On a branch that adds a gate, both sides use the new gate, so `New refusals` stays empty. The
  lines under the name of the new gate list its refusals. Use `--source .` in the checkout of the
  branch, so that the command runs the code of the branch.

## Judge a branch from a base

`--base <sha>` goes with `--branch <ref>`. It is the check of the stage agent and of `publish` of
the stage Job ([The phases of the stage Job](stage.md#the-phases-of-the-stage-job), #6705). The
command makes no fetch and reads no ref of the default branch: a merge during the run changes no
result. It judges only the change folders that `git diff --name-only <sha>..<ref>` names, on the
tree of the ref. The judge of each folder adds the rules of the stage plan:

- the rules of `staged_problems` of [`plan-check`](plan-check.md): the title and the body, the
  gates, the size of each group (`group-over-budget`) and the phrases;
- the documents check of each `Verification:` line of `tasks.md` (`docs-check`): a command that
  [the toolchain preset of the repository does not declare](stage.md#the-documents-check-of-a-plan);
- the test references of the removal scan (`removal-reference`): a test that names a function, a
  class or a constant that the plan removes, and that no task handles.

`--candidate <file>` gives the body candidate of the stage agent: the line `# <summary>`, then the
text of the body. The title and the body rules judge the texts that `stage_candidate.py` builds from
it, as `publish` builds them. The title comes from the summary, else from the issue title. The body
comes from the text, else from the Why of the proposal, else from the issue title. A closing keyword
in the candidate is a refusal (`candidate`).

The command exits 1 when a folder of the branch is not `ok`. With `--json`, the key `branch` holds
these folders in `failed`, and the command prints no other line.

`--issues <file>` reads the issues from an issue listing, a JSON list of issues with the number,
the title, the URL and the state, and the command opens no store. `prepare` of the stage Job writes
this listing. The dry run of a run with a base and a listing lists no fetch and no issue read.

## The open plan branches

`--branches` judges the plan of each open plan pull request in place of the default branch. The pass
reads each open draft pull request whose base is the default branch and whose body holds the plan
line `Plans #<issue>`. It leaves out a delivery branch, a plan pull request that a person made
ready, and a pull request of another base, and they get no result. It fetches the branch and the
default branch, and it judges the change folder of the head of the branch with the same plan reader,
the same gates and `openspec validate`. It applies the mechanical rewrite against the tree of the
default branch, so the rewrite sees the files that the branch holds after the rebase.

Each branch gets one result. The first rule that holds gives it.

| Result | Meaning |
| :--- | :--- |
| `rewritten` | The rewrite changes a file of the change folder. |
| `unchanged` | The rewrite changes no file. |
| `conflict` | The rebase conflicts with the default branch, or the rebased tree does not hold the plan that the rewrite expects. |
| `invalid` | The head holds no change folder of the plan, or a check refuses the rewritten plan. |

Without `--confirm` the pass prints one line for each branch, the files that its rewrite changes and
the reason that it leaves the branch as it is, and it pushes nothing. With `--confirm` it does this
for each `rewritten` branch:

- It opens a temporary detached worktree at the head that it read, and it runs
  `git rebase origin/<default>` there. The checkout of the caller stays as it is.
- It writes the rewrite, and it checks the result with the plan reader, the gates and
  `openspec validate`.
- It commits the changed files once, and it pushes the commit with
  `--force-with-lease=<branch>:<head>`.

The pass rebases and pushes only when the rewrite changes a file. A branch that only fell behind the
default branch gets no rebase and no push, so an open plan branch never moves to catch up. The rebase
rewrites the branch, so the push needs a lease: it goes through only while `origin` still holds the
head that the pass read, and it refuses a push that another session made. The push event starts the
checks of the pull request, so the pass dispatches no workflow.

A conflict, and a rewrite that a check refuses, leave the branch as it is. The pass aborts the
rebase, commits nothing and pushes nothing, and the report names the files that are not merged or the
gate that refuses the plan. A head that holds no change folder of the plan is `invalid`: no rewrite
brings a folder that the branch lacks.

The option takes no `--branch`, because it reads the open plan branches itself, and no `--json`.
`--confirm` needs `--source`, as it does without `--branches`, and `--dry-run` prints the reads and
the git commands of the pass.

## Policy

A new gate on merged plans only reports until this pass has run. The pass shows which plans the
gate strands. A person then decides, for each plan, to rewrite it, to plan it again, or to clean it
up. The pass closes no issue.

| Option | What it does |
| :--- | :--- |
| `--repo <owner/name>` | The repository. Without it, the origin of the checkout. |
| `--source <path>` | The clone to read. Without it, the model clone. |
| `--branch <ref>` | A ref of the clone. Compare its change folders with the default branch. |
| `--base <sha>` | With `--branch`: make no fetch, judge only the folders that the branch changes from the commit, with the rules of the stage plan, and exit 1 when one is not `ok`. |
| `--candidate <file>` | With `--base`: the body candidate of the stage agent, whose title and body the rules judge. |
| `--issues <file>` | Read the issues from an issue listing, and open no store. |
| `--branches` | Judge the change folder of each open draft plan pull request whose base is the default branch. Without `--confirm` it pushes nothing. |
| `--json` | Print the folders, the counts and the refusals of each gate as JSON. With `--branch`, the key `branch` holds the comparison. |
| `--confirm` | Write the rewritten files of each `rewrite` folder to the working tree of `--source`. With `--branches`, rebase, rewrite, check and push each open plan branch whose rewrite changes a file, once, with a lease. It needs `--source`, and it makes no commit of the files of the default branch. |
| `--dry-run` | Make no request: print the reads that a run makes, with placeholders. |

## Where the rules are

[roadmap-plan-recheck](../../openspec/specs/roadmap-plan-recheck/spec.md) holds the requirements.
