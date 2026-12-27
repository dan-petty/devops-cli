# Proposal: #11881

## Why

`devops brain digest` keeps its last answer for an outage of the endpoint in `brain/digest-<hash>.json` of the state folder of the user (#11881). Only the same call, with the same endpoint, repository, harness and size, replaces the file, and nothing deletes it. So private text stays on the workstation after the last checkout of the repository is gone, after the URL changes, or when nobody asks for the same size again. A purge of the brain does not reach it.

## What Changes

- `devops brain memory pull` deletes each `digest-<hash>.json` that nobody renewed for 7 days, by the rule that it has for the digest folders of the session hooks.
- With no `roadmap.brain.url`, a pull and a start of the stdio server delete all of them.
- Of a link, only the link goes. A digest that cannot be deleted keeps no other one.
- Each start of the stdio server deletes the old files and folders itself, because a start in a folder with no repository starts no pull.
- `SECURITY.md`, `docs/CLUSTER.md` and `docs/DEVCONTAINER_USAGE.md` give the retention.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/memory`: the two rules that delete the digest files, and the ADDED requirement "The cleanup of the digests follows no link and stops at no failure".

## Impact

When nobody renewed a digest for 7 days and the endpoint does not answer, the kept digest is the only one, and it goes too. A session then has no digest until the endpoint answers again. The change fits one pull request.

## Feasibility

- `git grep -n unlink src/devops_cli/roadmap/brain_remote.py` found nothing, so no code deleted the files.
- `state_file` in `src/devops_cli/roadmap/brain_client.py` gives the names, and the state folder also holds `breaker-*.json`, `memory-push-*.json` and `quarantine.jsonl`. The pattern `digest-*.json` matches none of them.
- `write_json_file` replaces a file with one step of the file system, so the time of a file is the time of the last answer.

## Existing Tool Considered

The two rules are in `brain_pull.py` since #9697, and this change gives them a second name pattern. A tool of the system such as `systemd-tmpfiles` or `tmpreaper` deletes old files, but the devcontainer runs neither, and no such tool knows whether a URL is set. The build costs about 0.1 M tokens and 0.1 agent-day. It deletes no internal code.
