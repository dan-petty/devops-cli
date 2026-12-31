# Proposal: #12305

## Why

The model conflict step gives the model numbered blocks (#12292). It stops at each conflict that is not in the text of a file, such as a file that one side renamed and the other side deleted. Before, the model decided such a file. The step also changes bytes outside the conflict, and it merges with a different diff algorithm than the rebase (#12305).

## What Changes

- A conflict that is not in the text is one block with the full file. The request names the sides that hold the file.
- `git merge-tree` names the type of each conflict. The step stops with the message of git at a type whose index stages do not hold the two sides, such as two different new names of one file, or a file and a folder with the same name.
- For each block the model takes one side or gives back a text. To take a side needs no text, so the reply for a long file stays short. The reply always names both fields, and a side together with a text is a fault.
- The bytes outside the blocks stay as git merged them, also in a file with CRLF line ends, bytes that are no UTF-8 text or no newline at its end.
- `git merge-file` uses `--diff-algorithm=histogram`, which is the algorithm of the rebase. The marker lines have 32 characters, or more when a side holds a line of 32 or more equal signs.
- The report of a stop names the fault of the second reply.
- The step stages no file of a rule that the default branch deleted. `git add` refused such a path.
- git reads the name of each file that the step writes or deletes after a reply as plain text. Before, the name `[a].txt` was a pattern that also matched `a.txt`.

Not changed: a file that both sides added with different file modes keeps the mode of the default branch.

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
- The step settled the conflict of #12270 with the model of the Service in one request of 125 s: 9 blocks, 13,479 characters. The merged tree has no conflict marker, and the 39 tests of the Vue site pass.

## Existing Tool Considered

git writes the merged text and the blocks, so the step holds no merge code. Mergiraf merges by syntax, but its list of languages has no Markdown (https://mergiraf.org/languages.html), and the long files are Markdown.
