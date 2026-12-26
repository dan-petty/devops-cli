# Design

## Context

Decision 6 of #9643 (`openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`) gives the job path. The issue names code of 2026-12-13. Three parts changed since then, and D3, D6 and D7 follow the code of today.

## Decisions

### D1. The reader does not trust the writer

The ids of a run go to the record of its item, and everyone reads it in a public repository. The writer picks the right entries (#11724), but a job cannot check that: it holds no right on the entries hash. So each entry of the digest now names its visibility. The reader takes only an entry of the scope of its repository or of the owner scope that is public. In a repository that GitHub reports as private, it also takes an entry of its own scope that is not public. An entry with no visibility counts as not public, and a repository with no answer counts as public. One limit stays: the reader cannot see that a digest names a private entry `public`. The writer copies the visibility from the entry itself, so such a digest needs a wrong entry or a second writer.

### D2. A run is one name

The holdout and the store need one name for a run. A pod does not know the uid of its Workflow. The name of the Workflow is unique for implement. The name of a stage Workflow is the hash of the text of the item, so a second attempt has the same name, and the run name adds the attempt. `prepare` writes the arm to the state file and `publish` reads it there, so both always agree. A run that a person starts has no Workflow. It is no part of the measure, so it always gets a digest.

### D3. The guard is the wrapper and a refusal in `publish`

The issue asks for a guard in `write_patch`. The stage row hands over its change folder only, so its patch never holds `.brain/`. The implement row makes no patch any more: `publish_branch` pushes the commits of the agent. A filter there would change commits that the hooks passed. So the wrapper deletes the folder, and `publish` refuses a path of `.brain/` and also each commit that touches it. A commit that adds a file and a later one that deletes it leave no trace in the change, but the push would publish the text before the gate reads it. The refusal ends the item as the refusal of a new link does: the stop names the path or the commit, and a retry is left.

### D4. A file is valid as a whole

One line that is not valid drops the file. A part of a file that a model wrote wrong gives no better evidence than no file, and the count shows how often it happens. The wrapper checks before the move, and `publish` checks again, because the agent can write the run folder.

### D5. A daemon thread bounds the time

One command of the store client ends after 2 s, but a run can send several. `prepare` and `publish` do their work in a daemon thread and leave it at their limit. After the limit no other proposal goes out. A proposal that is lost stays lost (decision 4 of #9643), and `unsent` counts it.

### D6. The Service writes the implement line

The stage run writes its own result line. The line of an implement Job comes from the row that started the Job, in another process, so the run leaves the facts in `implement.brain`. The key holds ids and counts and no text. A person can edit the record, so a value of another form gives no field.

### D7. Where the count of lost proposals is

The issue names the run record. Its hash holds the counts that a container writes at its end, and neither the stage row nor the implement row writes one. The count is on the result line, in `devops_cli_brain_proposals_total{outcome="unsent"}`, and in `implement.brain`.

### D8. A refusal of the store is an answer

`propose` answers a lesson that the gate refuses or that is over a cap, and it logs the rule. Such a proposal arrived, so it is not `unsent`.

### D9. What the accept step must know

A retry counts again. A second attempt of an item is a run of its own, and Argo repeats a `publish` step that ends with exit 75. So `exposed` and `wrong_flags` can hold the same entry of the same item more than one time. A flag goes out with the scope of the repository of the run, also when its entry is of the owner scope, because a job can write to its own scope only. The step that accepts proposals (#11843 or a later item) must know both: it counts an item one time, and it looks for a flagged entry in the owner scope too.

## Rejected alternatives

- A tool of the agent that calls the store. The agent would need a credential, which ADR 0061 forbids.
- A reader that asks the entries hash for the visibility. The user `sweep` has no right to it (#9691), and the read would cost one command for each entry.
- An amended branch with no `.brain/` commit. It would push commits that no hook checked.

## Risks

- An agent can ignore the text of its task and commit the folder. The run then stops and a retry starts from the old tip of the branch.
- It is not known if Kilo writes the file under `--auto --pure`. The result line holds the engine and the counts, so the measure shows it.
