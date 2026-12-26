# Proposal: #9695

## Why

No stage job and no implement job reads or writes the project brain. A lesson that one run paid for does not reach a later run. The `agent` container holds no credential of the store (ADR 0061), so a file of the run folder is the only way between the agent and the brain. #11724 writes a job digest for each repository, and nothing reads it. #11727 and #9691 let `propose` take a lesson and `wrong` flags with the origin `job`, and nothing sends them.

## What Changes

- `prepare` of a stage run and of an implement run reads the job digest of its repository with one `GET`. It ranks the entries by kind and by the words of the item, and writes at most 2,000 tokens to `work/brain-digest.md`.
- A hash of the run puts 10 % of the runs in a holdout with no digest, as the base of the measure.
- The task names the digest as data. It asks for at most one lesson and for a flag on each entry that is wrong, in `.brain/proposals.jsonl` of the clone, which git ignores there.
- The agent phase of each engine moves a valid file to `out/` and deletes `.brain/`. `publish` sends it with the origin `job`.
- `publish` refuses a change with a path of `.brain/` and a branch with a commit that touches this folder.
- The result line holds the arm, the ids of the entries and the counts. The record of an item holds them for the implement line, which another process writes. Two counters give the exposed entries and the flags.
- Each entry of the job digest names its visibility, so the reader takes only entries that are for its repository.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/job-digest`: the reader, the rank, the holdout, the hand-over of the proposals, the send, the result line, and the field `visibility` of an entry.
- `roadmap-phases`: `publish` refuses the files of `.brain/`, in a patch and in each commit of a branch.
- `roadmap-implement-job/record`: the key `implement.brain`.
- `roadmap-service-logs`: the write that records a new Job clears that key.

## Impact

A stage run and an implement run make one read of the store and, for an agent that proposes, a few writes of `brain-pending-job*`. The ACL user `sweep` of `prepare` and `publish` holds these rights already, so no template of the cluster changes. The task of an agent grows by about 280 tokens, and by at most 2,000 more when the agent reads the digest. A digest stays empty until the review of #11723 approves an entry. A digest that an older version wrote names no visibility, so a public repository gets no entry of it until the next `brain-daily`.

## Feasibility

At the base commit, both WorkflowTemplates (`k8s/devops/workflowtemplate-stage.yaml` and `k8s/devops/workflowtemplate-roadmap-implement.yaml`) give the user `sweep` to `prepare` and `publish` and nothing to `agent`. `sweep` reads `brain-jobdigest*` and `brain-deny*` and writes `brain-pending-job*` and `brain-limits:job:*` (`src/devops_cli/k8s/cluster_secrets.py`). `propose` runs the gate, the caps and the topic rule for the origin `job` (`src/devops_cli/roadmap/brain_store.py`).

## Existing Tool Considered

The change uses what the repository holds: `bm25_scores` for the rank, `count_tokens` for the cap, `propose` with the `limits` library for the caps of the store, `code_fence` for a data block, and the run folder of ADR 0061 for the hand-over. The alternatives check of the issue found no open tool that takes a lesson file from an agent with no credential.
