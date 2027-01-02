# Proposal: #12472

## Why

`devops scan agents` shows who can change the files that AI agents obey (#12465). To try it, a person must install devops-cli with Python 3.15, `gh` and zizmor. So a team cannot see the report on its own repository in a few minutes (#12472).

## What Changes

- The new workflow `agent-safety-check.yml` runs the check from the published runner image, and writes the report to the page of the run. It reads the repository that runs it, with read access only.
- The new guide `docs/AGENT_SAFETY_CHECK.md` gives the same file to other repositories. It shows a part of a report and says what the check cannot see. `README.md` and `docs/index.md` link it.
- Renovate moves the image in the two files once a month.

## Capabilities

### Modified Capabilities

- `agent-access-report`: the workflow that gives the report on any repository.

## Impact

- One new workflow, which is not a required check. No command, option, dependency or manifest changes.
- On a public repository, each person who is signed in to GitHub can read the report. That includes this repository, and the guide says so.
- The change fits one pull request.

## Feasibility

- The workflow ran on the pull request of this change, in the published image of v0.462.1 and with the token of its job. It took 2 minutes and 12 seconds, and the download of the image was 1 minute of it.
- That run read the merge rules of this repository, and its report gave the same two risks as a run with the account of the owner. It said that GitHub does not show who can skip the rules.
- Not run: another repository, a private repository and a repository with classic protection.

## Existing Tool Considered

- A reusable workflow in dan-petty/github-workflows. Its jobs use no image of a repository that depends on it (ADR 0063), and this check is the devops-cli image.
- A reusable workflow here. A caller pins a commit that holds the workflow, and that commit is known only after the merge. A complete file works from the first day, and its owner can read all of it.
- An action that runs the image (`uses: docker://`). GitHub then mounts the workspace and the command files of the runner in the container, which this check does not need.
