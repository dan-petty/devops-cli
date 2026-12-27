# Proposal: #11742

## Why

The daily review of the project brain judges if an entry may be read and how two entries relate (#11723). Nothing asks if a stored entry is still true. An entry with a past `review_by` stays active and stays in the job digests. The two entries of an open conflict stay out of each digest until something decides which one holds, and nothing does. The writer has the ops `confirm` and `stale` since #11728, and no code sends them for an entry of the store.

## What Changes

- The review gets two more classes. `conflict` is two approved entries with an open conflict, and `due` is an approved entry with a past `review_by`. A decision entry is in neither.
- Code reads the files that the entries name, at the head commit of the repository, and puts their text into the request as data. The model gets no tool, so `brain-daily` keeps its one container.
- A due entry gets `confirm` or `stale`. A conflict gives `stale` for the entry that does not hold. A verdict needs the words of the entry and of a file, or the name of a file that is missing. The review never sends `retire`: a stale entry stays in the store for 90 days, and a retired one for 30.
- The slots of the class `pair` are 3 in place of 5, and `conflict` has 2. The sum stays 50, and a class still gets the slots that the classes before it leave free.
- An entry that names no file gets no call and takes no slot, and the line of the run counts it.
- The review reads the entries of a claim again directly before the verdict, and the accept step runs after each verdict.
- The two classes have own requests to GitHub, and the conflicts come first. No wait for GitHub goes past the time of the run: `github_waits_end_by` gives the limiter that end.
- `GitHubClient` reads the head commit of the default branch, and a tree read keeps the git mode of each entry.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/review`: the classes, the evidence, the verdicts, the text that goes to a model, and the log.
- `metric-instruments`: the pairs of the counter `devops_cli_brain_review_total`.

## Impact

`roadmap.brain.mode` stays `plan`, so the merge changes no entry. From the first run after the release, the text of files goes to the model of `ai.tasks.brain_review` with the entries, by default the hosted group `deepseek-v4.1-flash-1214`. For a private entry these can be files of a private repository. The names of people and the phone numbers in these files go out too, because no pattern finds them. SECURITY.md rule 13 says so and names the two switches: `ai.tasks.brain_review.model: local/qwen3.8:27b` keeps the text in the cluster, and `roadmap.brain.mode: off` stops the daily run. The cap of 0.10 USD a day does not change.

The lessons and the `wrong` flags of jobs are #11863. An entry about a tool, a person or a decision outside the repository names no file, so this review never confirms it, and it stays due.

Fits one pull request: yes.

## Feasibility

**Premise verdict:** holds.

At the base commit, `write_entries` applies `confirm` and `stale` of the curator, and a search of `src/` finds no caller that proposes one of them for an entry of the store. `brain_state_metrics` counts due entries and open conflicts, and no step reads them. The App of the daily run reads the contents of the repositories of the Service: the jobs `stage` and `refine` read files with the same installation. `GET /repos/<repo>/commits?per_page=1` gave the commit of `git ls-remote origin HEAD` for this repository, and its tree of 36,126 entries came in one answer that GitHub did not cut.

## Existing Tool Considered

The change uses what the repository has: `GitHubClient` for the tree and the files, `bm25_scores` for the parts of a large file, `gate_text` for each part, `chat_structured` with its schema returns, and the writer of the verdicts. An agent framework with a file tool, such as Pydantic AI with a toolset or an MCP server of GitHub, would read files too. It would put a tool beside the key of the App, which ADR 0061 forbids, and it would not bind a quote to a file. The change adds no dependency.
