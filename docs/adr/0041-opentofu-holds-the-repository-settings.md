---
status: accepted
date: 2026-11-28
decision-makers: [owner]
issue: 7497
tracker: 5311
supersedes: ["0035"]
amends: ["0026", "0032"]
amended-by: ["0046", "0063"]
body-hash: ec61c1e13deca391e1764d8eb7872a302c2facf43dbd164ab5bcefe769e10ac6
---

# OpenTofu holds the repository settings that the provider can hold

## Context and Problem Statement

[ADR 0035](0035-the-onboard-command-owns-the-repository-settings.md) gave the repository settings to `devops repos onboard`, because no OpenTofu stack existed and the provider cannot hold the `code_quality` rule (`integrations/terraform-provider-github#3664`). The command became its own desired-state engine, with 15 bug issues in 30 days (#7318, #7476, #7489). A read-only plan imports devops-cli with no change (#7497).

## Decision Drivers

- An open tool makes the plan, the diff, the apply and the drift check (AGENTS.md rule 3).
- Each setting has one copy and one writer.
- An agent changes a repository setting only as code, with a review of the saved plan (AGENTS.md).
- No secret value goes into a state, a plan or a log.

## Considered Options

- **OpenTofu with `integrations/github` holds each setting that the provider can hold, and onboard keeps the rest**: chosen.
- **`devops repos onboard` keeps its own settings engine**: rejected, because it cannot remove a required check (#7489).
- **The command and OpenTofu both hold one setting**: rejected, because two copies of one setting drift.
- **safe-settings 3.0.0 or repository-settings/app v5.0.16**: rejected, because each needs a hosted App with write access.
- **`Mastercard/restapi` 3.0.0 for the settings that `integrations/github` cannot hold**: deferred until a read-only import plan of those objects shows no change.
- **A person merges, and `devops tf converge` applies the changes that it accepts**: chosen (owner decision of 2026-12-02, ADR 0046). A person applies each other change.
- **An apply on merge with no approval**: rejected, because agents merge infra and homelab pull requests.
- **An approval gate in a private repository**: rejected, because GitHub gives required reviewers to no private repository on the Free, Pro or Team plan.
- **GitHub-hosted runners with a remote S3 state**: deferred until a bucket exists that they can reach.
- **Runs with no state, from the import blocks only**: rejected, because a removed resource is not in their plan.
- **Secret values of environments and webhooks in the state**: rejected, because provider 6.13.0 has no write-only argument (upstream #3202).
- **OpenTofu state encryption**: deferred until a resource of a root holds a secret value.
- **A repository secret for the release key of a private repository on the Free plan**: rejected, because each branch can read a repository secret.
- **A paid plan or public visibility for a private repository that needs releases**: deferred until the owner changes the plan or the visibility.
- **The person marks the template pull request ready and merges it**: rejected, because it adds a person step.
- **The person adds the repository to `service.repos` and deploys**: rejected, because the command does it.

## Decision Outcome

Chosen option: "OpenTofu with `integrations/github` holds each setting that the provider can hold, and onboard keeps the rest", because the provider plans, applies and finds drift with no project code.

### 1. The homes of the code and the state

This restores decision 1 of [ADR 0026](0026-github-settings-are-opentofu-code-the-owner-applies.md), and amends [ADR 0032](0032-infrastructure-templates-live-in-four-homes.md) section 8. [ADR 0063](0063-five-repositories-form-a-strict-dependency-dag.md) moved the live roots:

- dan-petty/infra holds the module `tf/modules/github-repository`.
- dan-petty/homelab holds the roots `tf/github/<owner>` and `tf/github/<owner>-private`, with the module at an infra tag.
- `repositories.yaml` of a root holds the facts and the import IDs.
- Import blocks with `for_each` stay in the code, so a plan rebuilds a lost state.
- The Kubernetes backend holds the state in namespace `tofu-state`.

### 2. What OpenTofu holds

This restores decision 4 of ADR 0026. A root holds each repository, its vulnerability alerts, its workflow permissions, its `main` ruleset, and its environments with their branch policies and variables. Labels, secret values, webhooks, App registrations, packages, Projects and the organization security configuration stay out.

### 3. The `main` ruleset

This amends decision 7 of ADR 0026. A provider update drops each rule that the provider cannot hold (#3664), so `code_quality` and `code_coverage` go to a second ruleset, `quality`. `devops repos onboard` creates `quality` once, and the owner changes it. GitHub applies the most restrictive rule of the rulesets of a branch.

### 4. What onboard keeps

`devops repos onboard` keeps the template pull request, missing labels, the webhook check, the release key with its variable `RELEASE_APP_KEY_FINGERPRINT`, and the Service, cluster, RAG and OpenSpec rows. It creates no repository. Each setting that provider 6.13.0 cannot hold keeps one API call that names its upstream item: private vulnerability reporting (#2399), immutable releases (#2746), code scanning default setup (#3315), the Code Quality setup (#2877), and the creation of ruleset `quality` (#3664).

### 5. A person merges, and a command applies

This amends decision 3 of ADR 0026 (owner decision of 2026-12-02 on #7497):

- No workflow of infra plans, comments or applies, and infra registers no runner scale set, because it is public.
- After the merge, an agent runs `devops tf converge` ([ADR 0046](0046-an-agent-applies-the-github-settings-root-after-the-merge.md)). A second agent reviews the saved plan first ([ADR 0063](0063-five-repositories-form-a-strict-dependency-dag.md)).
- A person applies each other change with `devops tf apply --plan-file`.
- `devops gh api` refuses an agent's review of a pending deployment, and `devops tf apply` refuses an agent.

### 6. Decisions of ADR 0035 that stay

A private repository on the Free plan gets no release flow and no repository secret for a release key. The command marks the template pull request ready with auto-merge, and connects the Service only from a clean `origin/main`.

### Consequences

- Good, because each change shows in a saved plan before the apply, also a removal.
- Bad, because a person applies each change that `devops tf converge` refuses.
- Bad, because five API calls stay until the provider holds their settings.
- Bad, because the nightly drift check of the roots writes a difference only to the log of its pod, so no alert tells the owner that a person changed a setting on GitHub. A later change adds the alert.

### Confirmation

- After the import, `tofu plan -detailed-exitcode` of each root exits 0.
- A change that `devops tf converge` refuses stops before the apply, and no workflow of infra runs `tofu apply`.
- A plan that removes a required check shows an update of `github_repository_ruleset`.
- The drift job of #5328 runs `tofu plan -detailed-exitcode` on each root.
- The route-ownership test fails on an OpenTofu write route in onboard.

## More Information

- Design and evidence: `openspec/changes/archive/2026-12-25-7497-onboard-settings-opentofu/`.
- The rows of the command: [the onboard page](../repos/onboard.md).

## Status History

2026-12-03: Amended by ADR 0046, section 5: an agent runs the apply of one root with `devops tf converge`.
2026-12-08: Amended by ADR 0063, section 3.
2026-12-25: Accepted by the owner, the merge of the pull request of #7497.
