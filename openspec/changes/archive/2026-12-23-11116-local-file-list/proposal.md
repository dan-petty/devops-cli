# Proposal: #11116

## Why
A local file listing asks GitHub for a token, and in a job this starts a keyring daemon (#11116). `list_repo_files` runs `git ls-files`, which reads only the clone. The process runner looks up a token for that git child. In a job without a token, `gh auth token` starts `gnome-keyring-daemon`, which leaves one folder in the home folder at each run.

## What Changes
- Capability `subprocess-environment`: the listing of a git clone keeps git to local repositories and starts no token lookup.
- The rules for the token of a git child name the exception that the process runner has since #10392. A git child kept to local repositories gets no token.
- `SECURITY.md` names the same exception.

## Capabilities
- Modified: `subprocess-environment`.

## Impact
A listing starts one program, `git ls-files`, and leaves no keyring folder. A full clone, a subfolder and a full checkout of a blobless clone give the same files as before. The design names one known limit, for a sparse partial clone. The change fits one pull request.

## Feasibility
- The new test fails on the base, because a `gh auth token` child starts.
- With the two keys of `CONST_GIT_LOCAL_ONLY_ENV` on the call, the same test passes and the list is the same.

## Existing Tool Considered
git has the two keys, and the process runner reads them. `src/devops_cli/docs/adr_path_history.py` uses the same pattern. The change adds no new code path.
