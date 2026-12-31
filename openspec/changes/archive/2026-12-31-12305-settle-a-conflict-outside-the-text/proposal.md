# Proposal: #12305

## Why

The model conflict step gives the model numbered blocks (#12292). It stops at each conflict that is not in the text of a file, such as a file that one side renamed and the other side deleted. Before, the model decided such a file. The step also changes bytes outside the conflict, and it merges with a different diff algorithm than the rebase (#12305).

## What Changes

- A conflict that is not in the text is one block with the full file. The request names the sides that hold the file.
- For each block the model takes one side or gives back a text. To take a side needs no text, so the reply for a long file stays short.
- The bytes outside the blocks stay as git merged them, also in a file with CRLF line ends, bytes that are no UTF-8 text or no newline at its end.
- `git merge-file` uses `--diff-algorithm=histogram`, which is the algorithm of the rebase. The marker lines have 41 characters, because a heading can have a line of 32 equal signs.
- The report of a stop names the fault of the second reply.
- The step stages no file of a rule that the default branch deleted. `git add` refused such a path.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-phases`: the input and the reply of the shared model conflict step.
- `ai-structured-reply-constraint`: the name of the nested reply model, which #12292 changed.

## Impact

- New: `src/devops_cli/roadmap/phases/conflict_blocks.py`, which holds the block code of `rebase.py`.
- Changed: `src/devops_cli/roadmap/phases/rebase.py`, the imports of its callers and the prompt `roadmap_resolve_conflict.md`.
- No new dependency, setting, token or network access.

## Feasibility

**Premise verdict:** holds

- An independent review reproduced each case of the issue on the head of #12297, which `main` now holds. Each case is a test.
- The step settled the conflict of #12270 with the model of the Service in one request of 94 s: 9 blocks, 13,907 characters. The merged tree has no conflict marker, and 56 tests of the docs site pass.

## Existing Tool Considered

git writes the merged text and the blocks, so the step holds no merge code. Mergiraf merges by syntax, but its list of languages has no Markdown (https://mergiraf.org/languages.html), and the long files are Markdown.
