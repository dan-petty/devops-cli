# Proposal

## Why

A pass of `rag-ingest` that needs more than 2 hours ends as a failed Workflow, although it made progress and the next pass goes on where it stopped (#11750). Each new version of the chunker needs such a pass. The alert `ArgoWorkflowFailed` fires for a job that works, a real fault of a long pass looks the same, and the pod stops before it writes its log line and its counter.

## What Changes

- `devops ai rag ingest` reads the deadline that Argo gives its pod (`ARGO_DEADLINE`). It works for 90 % of the time until then and starts no new batch after that.
- A repository that is not finished keeps its stored files, gets no recorded head, and counts as `result="deadline"` in `devops_cli_rag_ingest_runs_total`. A warning in the log names it with the count of files that are left. The command exits 0.
- The alert `RagIngestBehind` reads the success of a repository over one day in place of one hour. A pass that stops by itself fires no `ArgoWorkflowFailed`, so this alert must stay active for longer: it ends when the repository is on time, or 24 hours after its last success.
- Each later repository of the pass still gets its visibility and the check of its head. So a repository that did not change is a success, and a repository that turned private is hidden in the same pass.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:

- `rag-ingest` (`openspec/specs/rag-ingest/spec.md`): one ADDED requirement, the metric requirement names the new result, and the requirement of the alert names the longer lookback.

## Impact

- Code: `src/devops_cli/ai/rag/ingest.py`, `src/devops_cli/ai/rag/indexer.py`, `src/devops_cli/commands/rag.py`, `src/devops_cli/config/constants.py`.
- The JSON output of `devops ai rag ingest` gets the keys `stopped` and `files_left`.
- `devops ai rag index` and a run outside Argo have no end and do not change.
- `workflowtemplate-rag-ingest.yaml` does not change.
- The item says that `RagIngestBehind` does not change. That holds for its limit, and not for its lookback: with one hour, a late repository would lose its last alert.
- A repository that is late for more than 24 hours has no `RagIngestBehind` any more.
- The alert of a repository that a person removed from the list stays for one day after its last success, and before for one hour.
- Fits one pull request.

## Feasibility

**Premise verdict:** holds

- The Workflow `rag-ingest-1798266960` ended on 2026-12-26 at 08:36 UTC with "retry exceeded workflow deadline", and the next pass did the rest until 09:37 UTC.
- The item proposes a fixed limit of 5400 seconds in the code and a test that compares it with `activeDeadlineSeconds` of the template. Argo gives the deadline itself, so no second number must agree with the template. In the controller of v4.1.8, `getDeadline` (`workflow/controller/workflowpod.go`) takes the earlier one of the deadline of the Workflow and the end of the retries (`backoff.maxDuration`, 10 minutes). A fixed limit would let a retry run past its end.
- A live pod of 2026-12-26 confirms it: a Workflow of 16:45:00 UTC with `activeDeadlineSeconds: 600` holds `ARGO_DEADLINE=2026-12-26T16:55:00Z`. A pod with no deadline gets the zero time `0001-01-01T00:00:00Z`.
- The item asks for a stop between two files. The indexer stores batches of chunks, and one batch can hold parts of two files, so the pass stops between two batches. A file that is stored in part is embedded again by the next pass, which takes the vectors that are stored (#11693).
- One batch that waits for the rate limit of the gateway can take longer than the last tenth of a short retry. Then Argo still ends the pod, as before this change.

## Existing Tool Considered

`activeDeadlineSeconds` of Argo ends the pod from outside and always counts as a failure. The pass reads the deadline that Argo already gives and builds no scheduler. Cost of the internal part: about 25,000 tokens to build and 2,000 tokens to keep, and 1 hour elapsed.
