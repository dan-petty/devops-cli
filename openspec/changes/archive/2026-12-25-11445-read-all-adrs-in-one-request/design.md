# Design

## Context

`read_adrs` in `src/devops_cli/roadmap/adr.py` is the one reader of the ADRs of a repository. See `proposal.md` for the cost of its requests.

## Goals / Non-Goals

**Goals:**

- One GitHub request for all the ADRs of a repository.
- The same ADRs, order, warnings and errors as before.

**Non-Goals:**

- A cache of the ADRs between the pods. One request for each unit is small.
- The other reads of a directory, `repository_files` and `repository_directories`. They need no text.

## Decisions

### One GraphQL query for the directory

The query reads `object(expression: "HEAD:docs/adr")` with the entries of the `Tree` and the `text` and `isTruncated` of each `Blob`. `HEAD` is the default branch, as in the contents request with no `ref`. GitHub gives all the entries of a tree in one answer, with no pages.

`_BLOB_ENTRY` selects the files. A folder and a submodule have another type.

### A text that is not whole comes from the contents

GitHub cuts the text of a large file and gives no text for a binary file. The store reads only these files through `repository_file`, as before. An ADR of this project has about 10 KB.

### The errors stay

- A directory that is not there gives a null object. The store raises `GitHubFileNotFoundError`, and `read_adrs` gives no ADR.
- A path that is a file gives an object with no entries, which is a malformed answer.
- Each other failure raises `GitHubOperationError`, and the run stops.

## Rejected alternatives

- **Read the files from the clone of the job.** The sweep row and the prepare phase have no clone when they read the ADRs.
- **Keep the ADRs in Valkey.** A cache needs a key for each commit, a limit and an ACL, to save one more request.

## Risks / Trade-offs

- The answer also holds the text of a file that is no ADR, such as `docs/adr/README.md`. The whole answer for this project has 790 KB.
