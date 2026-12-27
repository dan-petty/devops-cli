# Proposal: #9697

## Why

`devops brain memory push` (#9696) sends the memory notes of each harness to the brain, and `devops brain digest` gives one harness the notes of the others. No session reads that digest by itself. The design of #9643 (decision 7) wants it in the context of each new session.

## What Changes

- New command `devops brain memory pull`. It writes the digest of Claude Code and of Antigravity to a file for each repository in the state folder of the user, below a header that names the notes to fix and the number of unrecorded decisions. A pull reads for 50 seconds at most, one pull of a checkout runs at a time, and each pull deletes the files that no pull renewed for 7 days.
- Each start of the stdio MCP server starts this command as a detached process when `roadmap.brain.url` has a value in the config of the user. With no URL, a start deletes the files.
- `.claude/settings.json` and its template get a second SessionStart group, which prints the file at start, resume, clear and compact. `.agents/hooks.json` is new, in this repository and in the scaffold, and gives the file to Antigravity.
- The container start writes `.agents/mcp_config.json` only where git ignores it or where it is there already, because each project now has the folder `.agents/`.
- The skill `project-brain` says what to do with the digest.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/memory`: the pull, its files, its start and its hooks.
- `devcontainer-agent-config`: the two SessionStart groups, the hooks of Antigravity, and the copy of the MCP file.

## Impact

A workstation with `roadmap.brain.url` starts one more process with each stdio server, and that process makes three calls to the endpoint and one to GitHub. The files can hold private entries, with mode 0600. `SECURITY.md` says so. A workstation with no URL sees no change. An existing `.claude/settings.json` of another repository stays as it is, so a person or an agent adds the group there. The change fits one pull request.

Kilo is not in this change. The first design wrote an `instructions` entry in the user config of Kilo. A proof with Kilo 7.8.40 showed that each session of the user reads that entry, so a session in a public repository gets the private digest of another one. A plugin for Kilo is an issue of its own. The field `echo_candidate` of the refined issue is not in this change either: nothing reads it.

## Feasibility

- A real run with a home folder of its own, invented notes, and the app of the endpoint on a loopback address with 1 second for each digest: the server ended with 0 bytes on its standard output, and the pull ran on with parent process 1 and wrote the two files.
- Claude Code 2.1.347 ran in that home folder against a model endpoint on a loopback address. The request of a session in the checkout and in its worktree held the digest, and the one of a session in another repository did not. A file of 7,951 bytes arrived whole.
- Antigravity is not installed in the devcontainer. The format of its hook comes from https://antigravity.google/docs/hooks.

## Existing Tool Considered

The native SessionStart hooks of the two harnesses run the command, and `git`, `sha256sum`, `head` and `jq` of the image are enough for it. `platformdirs` and the digest client of #9694 give the rest. No open tool gives one digest to several harnesses. A second memory service such as `mem0` or `basic-memory` would hold the notes a second time, with no private gate and no accept step. The build costs about 0.8 M tokens and 0.75 agent-day. It deletes no internal code.
