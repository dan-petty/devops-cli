# Proposal: #12465

## Why

A file such as `AGENTS.md`, `.mcp.json` or `.claude/settings.json` tells a coding agent what to do and what it can use. A person who can change that file directs each agent that reads it (#12465). devops-cli scans such files for hidden text and scans workflows for weak spots, but no command says who must approve a change to them, or puts the parts together.

## What Changes

- `devops scan agents OWNER/REPO...` reads one or more GitHub repositories and gives one report, worst risk first.
- It names the agent files whose change needs nobody's approval, or the approval of anyone with write access.
- It names each workflow that a person with no rights can start and whose token can write, and says whether an agent runs there.
- It runs `devops scan injection` on the agent files and `devops scan workflows` on a copy of the workflow files.
- It matches each finding to the OWASP Top 10 for Agentic Applications, and says what it could not see.

## Capabilities

### New Capabilities

- `agent-access-report`: what `devops scan agents` reads, what it reports and what it says about the things that it cannot see.

### Modified Capabilities

- `command-dry-run-class`: `scan agents` prints its plan.

## Impact

- A new command and a new error, `RepositoriesNotReadError`. No option, dependency, manifest or workflow changes.
- The change fits one pull request.

## Feasibility

- `GET /repos/{owner}/{repo}/rules/branches/{branch}` gives the merge rules to an account with read access. Seven public repositories answered it on 2027-01-01, with 178 reads for the whole report.
- `GET /repos/{owner}/{repo}/branches/{branch}` gives `protection.enabled`, which shows classic protection to an account that cannot read its settings.
- Not run: a repository of a team, a repository with classic protection, and a private repository.

## Existing Tool Considered

- OpenSSF Scorecard scores the approvals, the code owner review and the token permissions of a repository. Its checks do not name agent files, and it does not say which files a missing approval leaves open.
- agentic-security-audit reads the agent files of each public repository of an organization, and advises a CODEOWNERS entry, but does not check one.
- ai-agent-checkup reads the workflows that run agents. Its README says that it cannot see rulesets.

None of them joins the three parts. The documents of these tools were read, and the tools were not run. Cost of building: about 1,800 lines, of which more than a third are tests, and no dependency.
