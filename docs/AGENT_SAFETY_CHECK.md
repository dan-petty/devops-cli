# Check your own repository: who can change what AI agents obey

Coding agents read files such as `AGENTS.md`, `CLAUDE.md` and `.mcp.json` before they work. A person who can change these files can direct each agent that reads them.

This check reads your GitHub repository and reports two things: who can change these files, and what the agents in your workflows can do. It changes nothing, and you install nothing.

## Run it

1. Save the file below in your repository as `.github/workflows/agent-safety-check.yml`.
2. Open a pull request with it. The check starts by itself.
3. Open the run from the checks of the pull request. The report is on the summary page of the run.

```yaml
name: Agent Safety Check

# Reports who can change the files that AI agents obey, and what those agents can do. The report is
# on the page of the run. Any repository can use this file with no change: the guide is
# https://github.com/dan-petty/devops-cli/blob/main/docs/AGENT_SAFETY_CHECK.md
on:
  workflow_dispatch:
  pull_request:
    paths:
      - ".github/workflows/agent-safety-check.yml"

permissions: {}

concurrency:
  group: ${{ github.workflow }}-${{ github.ref }}
  cancel-in-progress: true

jobs:
  report:
    name: Agent Safety Check
    runs-on: ubuntu-26.04
    timeout-minutes: 10
    permissions:
      contents: read # The check reads the repository and changes nothing.

    steps:
      - name: Write the Report to the Page of the Run
        env:
          GH_TOKEN: ${{ github.token }}
          IMAGE: ghcr.io/dan-petty/devops-cli/runner:v0.462.1@sha256:2db5a31220ac42e233c91f1bdde52e3ed6563420f29fccb4d631224dc4ed77fb
        run: |
          docker run --rm --cap-drop ALL --security-opt no-new-privileges --env GH_TOKEN \
            "$IMAGE" scan agents "$GITHUB_REPOSITORY" >> "$GITHUB_STEP_SUMMARY"
```

After the merge, you can start the check again. Go to **Actions**, then **Agent Safety Check**, then **Run workflow**.

On a public repository, each person who is signed in to GitHub can read the report. To read it alone first, use the command [`devops scan agents`](commands/scan.md#devops-scan-agents) on your own computer.

## Read the report

The worst risk comes first, and each risk has a fix. This is a part of a report on three sample repositories:

> **1. CRITICAL: Agent files can change with nobody's approval**
>
> OWASP: ASI01 Agent Goal Hijack
>
> - **example/web** (`.mcp.json`): A pull request can change .mcp.json, AGENTS.md, CLAUDE.md with nobody's approval. An agent that can write to the repository runs in .github/workflows/agent.yml. CODEOWNERS names an owner, but no rule requires their review.
>
> **Fix:** Name an owner for these files in CODEOWNERS, and turn on the pull request rule that requires a review from code owners. A repository with one owner needs a second account to approve.

The report is about the default branch. So a pull request that corrects a risk changes the report only after its merge.

A risk does not fail the run. The run fails when the check cannot read the repository, and the summary then gives the reason.

## What the check can do in your repository

- **Access:** the token of the job can only read the repository, and GitHub ends it with the job.
- **Your code:** the check reads files through the GitHub API. It makes no checkout and runs none of your files.
- **The program:** it is the published devops-cli image, pinned by its digest. So the program stays the same until you change the file. The container gets no Linux capability and no folder of the runner.
- **Time and size:** the image is a download of about 2.8 GB. The first run on this repository took about two minutes, and the download was half of it.

To move to a newer image, copy the file from this page again. To stop the check, delete the file.

## What the check cannot see

- **People who can skip the rules:** GitHub shows them only to an account that can change the rules. The report says so.
- **Classic branch protection:** only an administrator can read its settings. The report then calls the approval unknown, and does not guess. Rulesets do not have this limit.
- **Shared workflows and app tokens:** the report names them, but it does not read what they do.
- **Agents on a computer:** the check does not see how a person uses an agent, or the settings of that agent.
