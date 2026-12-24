# Proposal: #11372

## Why

A move to a new workstation loses the memory notes of the agents. No command and no page says what must move. On 2026-12-24 a hand-made archive held the settings and not `~/.claude/projects/`, so the new workstation started with no notes.

A copied folder does not help when the checkout has another path. Claude Code and Kilo name the memory folder from that path, and the checkout moved from `/workspaces/devops-cli` to `/workspaces/dev/repos/devops-cli`.

## What Changes

- `devops devcontainer export-state <archive>` writes the settings and the memory notes of Claude Code and Kilo to a tar file. It lists what stays behind: state that a tool builds again, and credentials.
- `devops devcontainer import-state <archive> --map <old>=<new>` restores them, and names each memory folder for the new checkout path.
- `docs/DEVCONTAINER_USAGE.md` gets the section "Move to a new workstation".

The change fits one pull request.

## Capabilities

- Added: `devcontainer-agent-state`.

## Impact

Two new commands. No other command changes. The archive holds private notes, so it has mode 0600 and the documentation tells to delete it.

## Feasibility

**Premise verdict:** holds

| Claim | Proof |
| --- | --- |
| Claude Code replaces each character that is not a letter or a digit by `-`, and cuts a name over 200 characters and adds a hash | [Session docs](https://code.claude.com/docs/en/sessions), and three runs of Claude Code 2.1.347 in an empty `CLAUDE_CONFIG_DIR`: `My_App.v2 x` gave `My-App-v2-x`, and a path of 273 characters gave 200 characters and `-djvzv9` |
| Claude Code reads the folder that an import writes | An export and an import with `--map` between two empty home folders, then a start of Claude Code 2.1.347 in the new checkout: it wrote its transcript beside the restored `memory` folder and made no second project folder |
| Kilo names its folder `<name>-<first 12 digits of the SHA-1 of the path>` | [Memory docs of Kilo](https://github.com/Kilo-Org/kilocode/blob/main/packages/kilo-docs/pages/customize/context/memory.md), and `identity()` in `packages/kilo-memory/src/storage/paths.ts` |
| `find_secret` does not keep ordinary notes out | It found nothing in 658 Markdown files of this repository under 20,000 characters, and found the planted token |

## Existing Tool Considered

- `podman volume export` and `podman volume import` copy the whole home volume with its credentials and caches. They need a volume at both ends, and they rename no folder. They stay the full copy.
- chezmoi manages files that a person writes, not state that a tool writes.
- Claude Code documents `claude purge` to delete the state of a project. It documents no export.
- Kilo documents no export of its memory.

The change builds one module of 371 lines on the standard `tarfile` module, two commands and their tests. The build took about 70,000 output tokens and one hour. The cost to keep it is one changed function when a tool changes the name of its folders. The change deletes no code.
