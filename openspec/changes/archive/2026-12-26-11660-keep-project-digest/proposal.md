# Proposal: #11660

## Why
In a checkout of `devops-cli`, each `devops brain search` builds the project digest again (#11660). The search keeps the digest only in the memory of its process, and each command, and each start of the stdio MCP server, is a new process. The build takes most of the time of a search.

## What Changes
- The search keeps the digest in the user cache folder. A later process with the same checkout, commit, changed files and release reads that file and builds nothing.
- A file that is missing or damaged is built again. A folder that cannot be written costs the next process a build and stops no search.
- An atomic write that fails removes its temporary file. Before, `write_text_file` left one file for each failed write.

The change fits one pull request.

## Capabilities
- `project-digest`: a later process reads the digest that an earlier one kept.

## Impact
The first search after a new commit, an edit or a release takes as long as before. Each later one skips the build. The cache folder holds at most 32 files of about 280 kB. No setting is new.

## Feasibility
Measured on 2026-12-26 on one host with a load average of 25, with an empty cache folder: `devops brain search "roadmap.brain.url" --repo dan-petty/devops-cli --json` took 30.9 s, then 7.3 s and 7.5 s in two new processes. The kept file has 279 kB, and a read of it takes 0.003 s. `git status`, which names the changed files, takes 0.18 s.

## Existing Tool Considered
- No other command writes a digest file: the knowledge base index names its sections, and the `project_digest` tool gives it as an answer.
- `platformdirs`, a declared dependency, gives the user cache folder, `write_text_file` gives the atomic private write, and the pydantic model reads the file. The change uses the three.
- `diskcache` is not a dependency, and its SQLite file adds nothing for one small file for each key. `cachetools` keeps values in memory only. `response_cache.py` holds the answers of models.
