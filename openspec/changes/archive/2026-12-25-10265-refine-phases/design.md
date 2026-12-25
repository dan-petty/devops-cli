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
Each file is a pydantic model with `extra="forbid"`. `publish` takes the item, the repository, the round input, the draft and the decision from `state/`, which no model phase mounts. It reads one file of a model phase, `verdict/review.json`, with the size limit and the link check of `read_run_file`. An output that names another item, holds an unknown key or gives no answer ends the unit with no write.

### D3: `UnitWrites` caps the writes of the unit
`read` and `publish` give the engine a store that passes each read on and checks each write. The unit declares seven kinds of write with a cap each, and refuses the other eleven write methods of `RoadmapStore`. A write goes only to the item, to an issue that the unit filed for a deferred part, and to an issue that intake found as the same part of a stopped unit. A test fails when `RoadmapStore` gets a write that no list names. This is the engine's own writer behind a gate, so the writes stay the same.

### D4: Intake plans run in three steps with `plan_intake` itself
`IntakeSnapshot.read` keeps the reads before the first model call (`read`), `ask_model` plans on the snapshot (`judge`), and `replayed_plan` plans again with the kept answers and the live store (`publish`). So intake has one implementation. `judge` asks only for a round that the review approves, as before.

### D5: A model failure is an output
A model phase that got an error of the provider writes it as data and exits 0. `publish` then records the failure on the item as a round does, and exits 1, or 10 for a refused key. Else the item would keep its check-out until the deadline.

### D6: `prepare`, `agent` and `read` are init containers, and `judge` and `main` are a `containerSet`
An init container keeps the pod `Pending`, and a container of a `containerSet` that ended keeps it not ready. `KubePodNotReady` fires after 15 minutes of each state and files an issue (#10284, guideline T5). Measured on 2026-12-25 over 7 days (975 minutes with the end of a unit): a unit takes 142 s at p50, 691 s at p95 and 1626 s at most.

| Shape | Units over 900 s Pending or not ready in 7 days | Retry on 75 of `read` | `agent` ends before a phase with the App key starts |
| :--- | :--- | :--- | :--- |
| Five phases with init containers only | 16 | yes | yes |
| `prepare` as init container, four in a `containerSet` | about 5 | no: Argo gives only the exit code of `main` | no |
| Chosen: three init containers, `judge` and `main` in a `containerSet` | about 9 | yes, through the message | yes |

The chosen shape keeps the retry of the unit and gives the phase with the tools the strict order of the kubelet. It costs about one alert each day in place of two.

`judge` and `main` request 125m CPU and 256Mi each, so the pod keeps its request of 250m and 512Mi. Each container keeps the limit of 2Gi: the peak of the one container was 1185Mi. The deadline of the Workflow stays 3600 s.

`main` runs `publish`, because Argo reads the exit code of the container `main` only. The containers of a `containerSet` run at the same time, so `judge` mounts an empty volume of its own read only at `/run/roadmap/state`, and the admission policy refuses a template without it, as for the stage agent.

### D7: The model phases make no GitHub request
`agent` and `judge` call `require_agent_no_github_credentials` first, open no roadmap, and mount the clone read only. The clone is blobless, so git could fetch an old blob from GitHub: `GIT_NO_LAZY_FETCH=1` stops that. Neither container has the Qdrant token, as for alternatives, so the research index gives no stored page to an investigation in the pod.

## Rejected alternatives
- **The review before the reads of the dependencies, in three containers.** `_resolve_release_block` changes the input of the review, and the review reads the pull requests that the plan names, with a request to GitHub and a `git fetch`. The intake of a deferred part reads GitHub after the proposal and asks a model after the approval. So this order changes the prompts and the decisions, or it needs GitHub in the model container.
- **A snapshot of all reads in `prepare`, in three containers.** The reads that the reply names are not known in `prepare`: the issue of a suspected block, an item of another repository of `service.repos`, a named pull request, and the listing of the target repository of a deferred part.
- **A recorded store that replays each read.** It needs a serial form for each read method of `RoadmapStore`, and a miss is still possible for a read that the reply names.
- **A typed list of writes that a model phase proposes.** The model phases propose no write here. They give the draft and the review, and the engine decides the writes in `publish`, as before. A list would copy the rules of `RefineWriter`.
- **Deferred parts with no intake plan.** The new issues would lose their type, Priority and duplicate check.
