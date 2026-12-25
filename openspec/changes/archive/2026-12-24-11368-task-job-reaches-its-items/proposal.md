# Proposal: #11368

## Why

The Service files `type/task` items, but no task job works one. The steps of the job and its template are merged, and faults between them stop each run: the row is off, no New task item becomes due, the pod has no checkout, a stopped run leaves no record, the budget counts cached tokens, the web tools have no network path, and one failed Workflow blocks the lane for 8 days.

## What Changes

- A task item is due when it is Ready, or when it is New and no run ended on the same text. A trusted author must have opened it. A task item that the task job filed waits for Ready.
- The step reads the due check again at its start and works in a clone of the repository of the item.
- The token budget counts new tokens. After 80% of the budget or of the time, the run loses its tools and answers from what it read.
- A reply with a placeholder finding, or an answer with no source, is refused. The run gets 200 requests and 300 tool calls, twice the counts of refine.
- A run that leaves the item open records the hash of the text. A stop writes one comment with its reason.
- A failed Workflow holds only its own item, for 24 hours. A transient fault ends with exit code 75.
- The row runs second in a sweep, and an item that depends on an open issue waits.
- An answer closes the item only when each action was made. The comment holds the text of the other actions. Two task items that update one issue each have an entry of their own.
- A `file_issue` action needs a title that stage takes. The model gets the open issues of earlier runs, and the text of trusted accounts only.
- The inbox lists each task item that waits for a person.
- The cluster runs the row with the mode `on`, with a window of 256,000 tokens, and the pod gets the paths to SearXNG and to the browser server that the refine pod has.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-task-row`: the due check, the stop and the publish step.
- `roadmap-inbox`: the class `task`.

## Impact

The Service starts to work the open task items of each repository in `service.repos`, one item of a repository at a time and one Workflow in the cluster. A run on #11343 used about 160,000 new tokens in 199 seconds. The run writes comments, issues and the state of the item with the token set of the task job. The permissions of the token do not change.

## Feasibility

- `kubectl -n devops exec deploy/roadmap-service -- git rev-parse HEAD` ends with `fatal: not a git repository`.
- `devops gh issue list --label type/task --state all` shows only items with `status/new`.
- Two runs of `run_task_agent` on #11343 with the model of the cluster and no publish step: the first one stopped at 4,000,000 total tokens with no reply. The second one gave the verdict `answered` at 3,450,680 input tokens, of which 3,316,224 were cached.

## Existing Tool Considered

pydantic-ai gives `UsageLimits`, `Hooks` and `PrepareTools`, and the change uses them. `UsageLimits` has no limit that leaves out the cached tokens, so the hook of the time limit, which exists, also reads the new tokens. Argo Workflows gives the retry and the deadline. The change adds no dependency.
