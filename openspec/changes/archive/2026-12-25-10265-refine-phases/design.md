# Design

## Context
A round of refine for one item makes these steps in this order:

1. It selects the item with the rules of a round, and reads the item, its comments, the files and the related items.
2. It asks the model for the proposal. The model reads the clone and the web with tools.
3. It checks the proposal with code, resolves the blockers, checks the item out, and reads the pull requests that the item or the plan names.
4. It asks the review model.
5. It plans each deferred part with intake, which reads the target repository and asks a model.
6. It writes the result.

Step 3 reads GitHub, and what it reads depends on the reply of step 2. The input of step 4 depends on step 3.

## Decisions

### D1: Five phases, `prepare`, `agent`, `read`, `judge` and `publish`
Each phase runs one or more stages of the engine:

| Phase | Key | Stage of the engine | Writes |
| :--- | :--- | :--- | :--- |
| `prepare` | App | the selection and `read_round` | `state/state.json`, `work/input.json` |
| `agent` | model | `draft_round` | `out/draft.json` |
| `read` | App | `decide_round`, and the reads of intake for each deferred part | `state/decision.json`, `work/review.json` |
| `judge` | model | `review_round`, and the model calls of intake | `verdict/review.json` |
| `publish` | App | `finish_round` and `RefineWriter` | the writes of the unit |

The order of the decisions and the prompts do not change. A test runs nine cases in one process and on the phases, and compares the prompts, each write in its order, the issues and the exit code. The fixture of `tests/roadmap/refine/conftest.py` runs each other refine test with a JSON file between the stages and with the capped store.

### D2: The stages exchange typed values, and `state/` holds what `publish` trusts
Each file is a pydantic model with `extra="forbid"`. `publish` takes the item, the repository, the round input, the draft and the decision from `state/`, which no model phase mounts. It reads one file of a model phase, `verdict/review.json`, with the size limit and the link check of `read_run_file`. An output that names another item, holds an unknown key, gives no answer or has a verdict that does not agree with its findings ends the unit with no write.

### D3: `UnitWrites` caps the writes of the unit
`read` and `publish` give the engine a store that passes each read on and checks each write. The unit declares seven kinds of write with a cap each, and refuses the other eleven write methods of `RoadmapStore`. A write goes only to the item, to an issue that the unit filed for a deferred part, and to an issue that intake found as the same part of a stopped unit. A test fails when `RoadmapStore` gets a write that no list names. This is the engine's own writer behind a gate, so the writes stay the same.

### D4: Intake plans run in three steps with `plan_intake` itself
`IntakeSnapshot.read` keeps the reads before the first model call (`read`), `ask_model` plans on the snapshot (`judge`), and `replayed_plan` plans again with the kept answers and the live store (`publish`). So intake has one implementation. `judge` asks only for a round that the review approves, as before.

### D5: A model failure is an output
A model phase that got an error of the provider writes it as data and exits 0. `publish` then records the failure on the item as a round does, and exits 1, or 10 for a refused key. Else the item would keep its check-out until the deadline.

### D6: The four phases before `publish` are init containers, as for alternatives
The kubelet starts an init container after the one before it ended, and the container of the template after the last of them. So the pod has the shape of `roadmap-alternatives` with two more phases:

- `agent` and `judge` ended before `publish` starts. No container with the model key runs beside one with the App key, and `judge` needs no volume of its own to keep the state folder from a rename.
- Argo reads the exit code of the container `main`, which runs `publish`. The message of the node holds the exit code of an init container. So an exit 75 of each phase starts the unit again.
- One phase runs at a time, so each container has the request that the one container had, and the pod keeps its request. The peak of that container was 1185Mi in 7 days, under the limit of 2Gi. The deadline of the Workflow stays 3600 s.
- The test of #11220 reads the commands of this shape with no change.

A `containerSet`, as `roadmap-stage` has, was the other shape. Its containers run at the same time, so `judge` would run beside the container with the App key and share the request of the pod with it.

An alert is no reason against init containers. A unit takes 142 s at p50, 691 s at p95 and 1626 s at most (7 days before 2026-12-25), so some pods stay `Pending` for more than 15 minutes. The rule `KubePodNotReady` of `dan-petty/homelab` leaves out a `Pending` pod whose init container runs since 2026-12-17 (`k8s/monitoring/prometheus-values.yaml`), and it still counts a `Running` pod that is not ready, which a `containerSet` pod is after its first container ended. Guideline T5 names that exclusion now.

**What stays open.** Argo v4.1.8 mounts its volume `/var/run/argo` writable in each container of a pod, also in an init container of the template, and the container `main` runs the binary `argoexec` from it (`workflow/controller/workflowpod.go`; the live pods show the mount). So a model phase that runs code of an attacker could replace what `publish` starts with. That needs code execution: `agent` and `judge` have tools that read the clone and the web, and no shell. A template cannot take the mount away, and it is the same in each template whose phases share a pod, so this change does not close it. The init-less pod layout of Argo (`initlessPod`, Beta in v4.1.8) mounts the binary from an image, read only. It is a setting of the controller, so it is a change of `dan-petty/homelab`.

### D7: The model phases make no GitHub request
`agent` and `judge` call `require_agent_no_github_credentials` first, open no roadmap, and mount the clone read only. The clone is blobless, so git could fetch an old blob from GitHub: `GIT_NO_LAZY_FETCH=1` stops that. Neither container has the Qdrant token, as for alternatives, so the research index gives no stored page to an investigation in the pod.

## Rejected alternatives
- **The review before the reads of the dependencies, in three containers.** `_resolve_release_block` changes the input of the review, and the review reads the pull requests that the plan names, with a request to GitHub and a `git fetch`. The intake of a deferred part reads GitHub after the proposal and asks a model after the approval. So this order changes the prompts and the decisions, or it needs GitHub in the model container.
- **A snapshot of all reads in `prepare`, in three containers.** The reads that the reply names are not known in `prepare`: the issue of a suspected block, an item of another repository of `service.repos`, a named pull request, and the listing of the target repository of a deferred part.
- **A recorded store that replays each read.** It needs a serial form for each read method of `RoadmapStore`, and a miss is still possible for a read that the reply names.
- **A typed list of writes that a model phase proposes.** The model phases propose no write here. They give the draft and the review, and the engine decides the writes in `publish`, as before. A list would copy the rules of `RefineWriter`.
- **Deferred parts with no intake plan.** The new issues would lose their type, Priority and duplicate check.
- **`publish` as an init container too, and a container `main` with no key.** No container with a key would run `argoexec`. But the pod gets a sixth container that has no work, `publish` loses its exit code in Argo, and the other phased templates keep the open point. The setting of the controller closes it for each of them.
