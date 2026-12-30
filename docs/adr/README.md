# Architecture decision records

This folder holds the architecture decision records of devops-cli. Each record holds one decision in the [MADR 4](https://adr.github.io/madr/) form. The alternatives check of the roadmap reads the records in force (`src/devops_cli/roadmap/adr.py`). `tests/invariants/test_adr_records.py` fails when a record breaks a rule of the front matter, of a link, of the body hash, of the length or of the section of a tool record. It does not hold every rule of this page: it reads no form of a `Status History` line, no ending of an option, no `Confirmation` section and no heading of the template. `tests/docs/test_docs_adr_records.py` holds the hash and the index, `tests/invariants/test_adr_superseded_citations.py` holds the citation, and the `rumdl-adr-template` hook holds the headings of the template.

## When to write a record

Write a record for a choice that is difficult to reverse:

- A structure of the code or of the system.
- A quality attribute, such as security, cost or speed.
- A dependency or a tool.
- An interface.
- A process.

A value, a permission, a table row, a timeout or a rename is not a record. Write it in the OpenSpec change, in its spec and in the issue.

## Front matter

Each record starts with a YAML front matter. MADR 4 defines `status`, `date`, `decision-makers`, `consulted` and `informed`. The project adds the other keys. A key that has no value is not written.

| Key | Value |
| :--- | :--- |
| `status` | `proposed`, `accepted`, `rejected`, `deprecated` or `superseded`. A `proposed` record has the active change of its issue. |
| `date` | The date of the decision, as `YYYY-MM-DD`. |
| `decision-makers` | Roles only, such as `[owner]`. Never the name of a person. |
| `issue` | The number of the issue of the pull request that writes the record. A pull request that writes several records names its own issue in each one. The More Information section names the issue that asked for the decision. |
| `tracker` | The number of the tracker issue of the items that build the decision. |
| `supersedes`, `superseded-by` | The numbers of other records, each as a quoted string of four digits: `["0017"]`. |
| `amends`, `amended-by` | The numbers of other records, in the same form. |
| `body-hash` | The SHA-256 of the body. An accepted record has it. |
| `kind` | `tool` only. Set it on a record that picks a tool, a library, an extension or a workflow engine. The record then has the section `Leaving the Tool`. |

Write each record number in quotes. YAML reads an unquoted `0017` as the octal number 15, so the test refuses it.

The alternatives check reads only the records in force: a record with `status: accepted` that no record supersedes.

## Approval

1. An agent writes a new record with `status: proposed` and `decision-makers: [owner]`, in a draft pull request. The record names in `issue` the issue of that pull request, so the folder `openspec/changes/<issue>-<slug>/` is active while the record is proposed.
2. When the checks pass, the agent sets `status: accepted` and `body-hash`, and marks the pull request ready. `uv run pytest -n 0 tests/invariants/test_adr_records.py` gives the hash of the body when the front matter has none.
3. The merge by the owner accepts the record. Only a person merges, so each accepted record on `main` has the approval of the owner. When the owner refuses the record, the pull request closes with no merge.

The pull request that archives the change of a record sets `status: accepted` or `status: rejected` and `body-hash` in the same pull request. `tests/invariants/test_adr_records.py` fails on a record with `status: proposed` whose `issue` has no active change folder, so no record outlives its change.

Each record has its own number. Take the next free number of `origin/main` at each rebase. The test refuses a second record with the same number.

## An accepted record does not change

The body of a record is its text after the front matter, with no `Status History` section. After acceptance, a pull request changes an accepted or a superseded record only in these ways:

- It changes a status key of the front matter: `status`, `superseded-by` or `amended-by`.
- It adds one dated line for each fact that became out of date, at the end of the `Status History` section. One pull request can add several lines.
- It fixes the target of a broken link.

The test calculates the hash of the body again, with no link target, and fails when it is not `body-hash`. So an edit of the body in place fails. An agent never edits the body of an accepted record.

## Status history

`## Status History` is the last section of a record. A record gets it with its first line. When a pull request makes a fact of a record wrong, the same pull request adds the line (AGENTS.md rule 8), and the `adr-path-history` hook checks for it when a change moves or deletes a path named in an accepted record. Each line has 30 words or fewer after its date, in one of these forms:

- `YYYY-MM-DD: Amended by ADR NNNN, section S.`
- `YYYY-MM-DD: Amended by the owner decision in #N, section S.`
- `YYYY-MM-DD: Superseded by ADR NNNN.`
- `YYYY-MM-DD: Supersedes ADR NNNN (#N).`
- `YYYY-MM-DD: Fact out of date: <what> (#N).`
- `YYYY-MM-DD: Living detail moved to <path> (#N).`

The notes and the Status sections that the records held before 2026-11-12 are in this section word for word, before the dated lines.

## Supersede a record

- The new record sets `supersedes`. The same pull request sets `status: superseded` and `superseded-by` on the old record, and adds its `Superseded by` line. The test fails on a link that goes in one direction only, and on a link to a record that does not exist.
- The alternatives check does not read a superseded record. So the new record writes again each rule and each rejected option of the old record that stays in force.
- Do not amend a superseded record.
- After the third amendment of a record, the next change supersedes the record.
- When the body of a record contradicts the code, the next change supersedes the record.
- A count, a path or a command in the body of a record that is out of date gets a `Status History` line of the form `YYYY-MM-DD: Fact out of date: <what> (#N).` The body stays as it is.
- Code, tests, manifests, skills, and docs cite the record in force. The pull request that supersedes a record moves the citations of the old record in `src/`, `tests/`, `.github/`, `k8s/devops`, `k8s/README.md`, `docs/` (outside `docs/adr/`), `openspec/specs/`, root `*.md` files, and `.agents/skills` (including `.conf` files). The archived OpenSpec changes and `CHANGELOG.md` are history, and they keep their citations. A living spec keeps a citation that is a scenario input or a record of a past event. That citation needs an entry in `_HISTORY_EXCEPTIONS` of `tests/invariants/test_adr_superseded_citations.py` with the file, the record and a reason.
- A sweep that renames a term does not change `docs/adr/`.

## Length

A record after ADR 0025 has a body of 1,000 words or fewer, a title of 10 words or fewer and a slug of 60 characters or fewer. The test fails when a record breaks a limit. Put designs, catalogues, row tables, cutover plans, caps and measurements in the OpenSpec change and its spec, in a setting or in a document, and link them under More Information.

The alternatives check sends at most `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS` tokens of decisions (`src/devops_cli/config/constants.py`), and it leaves out the oldest records that do not fit. The records in force keep at least 1,000 tokens under this cap. A pull request that changes them also writes their count and their total in the comment of the constant. `test_adrs_in_force_keep_headroom_and_matching_constant_comment` checks the margin and the comment. When a record does not fit, supersede records or shorten options first. Then raise the cap, at most to an eighth of the planner window, and write the raise in the body of the pull request. Short option bullets keep the budget.

## Leaving the tool

A record that sets `kind: tool` has a level-2 section `## Leaving the Tool`, after `### Confirmation` and before `## More Information`. The section has three paragraphs. Each paragraph starts with its label in plain text, not in bold:

- `Interface:` the standard interface through which the project uses the tool, such as a Kubernetes Job, a RuntimeClass, an OCI image, MCP, OTLP, an OpenAI-compatible API or a git remote, and the one adapter module that holds the code of the tool.
- `Revisit when:` the measured signal that makes the choice due for review, such as a success band, a cost, a maintenance state or a new scope.
- `Exit cost:` what a replacement changes, in files or in tokens and time.

The test fails for each record with `kind: tool` that lacks the section or one label. No record of an earlier number is exempt, because no record set the key before the rule. A record without the key has no such section. An accepted record cannot get the key later, because the key is a change of its front matter that the rules above do not allow.

## Considered options and confirmation

A record has one `Considered Options` section. Each option is a bullet that ends in one of these forms:

- `chosen.`
- `rejected, because <reason>.`
- `deferred until <condition>.`
- `adopted.`

The alternatives check reads this section. It reads each option whose subject names a tool and that does not say `chosen`, `adopted` or `deferred until` as a tool that the project refused. An option that says `deferred until <condition>.` refuses no tool (#8529). So an option that says `rejected` refuses the tool that it names, and an option that says `deferred until` keeps the tool open. No option refuses a tool that the title of its record names.

A record has a `Confirmation` section. It names the test, the hook or the metric that shows that the code keeps the decision.

## Merge record changes one at a time

Each change of a record in force changes the hash of the decisions that the alternatives check reads (`adr_hash` of `src/devops_cli/roadmap/alternatives.py`), and each checked item becomes due again. So one pull request changes the status keys of many records at one time, and the pull requests of new records merge one at a time, in the order of their tracker.

## Template

```markdown
---
status: proposed
date: YYYY-MM-DD
decision-makers: [owner]
issue: N
supersedes: ["NNNN"]
kind: tool # only for a record that picks a tool
---

# Title of 10 words or fewer

## Context and Problem Statement

The problem in two or three sentences, with its evidence.

## Decision Drivers

- A driver.

## Considered Options

- **Option 1**: chosen.
- **Option 2**: rejected, because <reason>.
- **Option 3**: deferred until <condition>.

## Decision Outcome

Chosen option: "Option 1", because <reason>.

### Consequences

- Good, because <reason>.
- Bad, because <reason>.

### Confirmation

The test, the hook or the metric that shows that the code keeps the decision.

## Leaving the Tool

Only with `kind: tool`.

Interface: The standard interface, and the one adapter module.

Revisit when: The measured signal.

Exit cost: What a replacement changes.

## More Information

The links to the OpenSpec change, the spec, the settings and the issue.
```

The `rumdl-adr-template` hook of `.pre-commit-config.yaml` checks these headings with MD043 for each record after ADR 0059, with the configuration `.rumdl-adr.toml`. It requires the title, then `## Context and Problem Statement`, `## Decision Drivers`, `## Considered Options`, `## Decision Outcome`, `### Consequences`, `### Confirmation` and `## More Information`, in this order. It allows other headings between `### Confirmation` and `## More Information`, such as `## Leaving the Tool`, and after `## More Information`, such as `## Status History`.

## Index

`uv run devops docs generate` writes this table from the front matter of each record, and `uv run devops docs check` fails when the table is out of date.

<!-- ADR_INDEX_START -->

| Record | Title | Status | Date | Links |
| :--- | :--- | :--- | :--- | :--- |
| [0001](0001-github-is-the-roadmap-source.md) | GitHub is the roadmap's source of truth | superseded | 2026-10-01 | superseded by 0042; amended by 0012, 0016 |
| [0002](0002-roadmap-jobs-act-as-a-machine-account.md) | Roadmap jobs act as a machine account with a classic token | superseded | 2026-10-01 | superseded by 0015; amended by 0016 |
| [0003](0003-polling-is-how-the-roadmap-sees-changes.md) | Polling is how the roadmap sees changes; webhooks only cut latency | superseded | 2026-10-01 | superseded by 0017, 0021; amended by 0016 |
| [0004](0004-ci-is-the-authoritative-gate.md) | CI is the authoritative quality gate for merges into release and main | superseded | 2026-10-06 | superseded by 0043; amended by 0012, 0014 |
| [0005](0005-review-findings-come-from-tools-not-models.md) | Review findings come from tools and checked facts; models explain and plan | superseded | 2026-10-08 | superseded by 0053 |
| [0006](0006-github-session-requests-go-through-gidgethub.md) | The GitHub session sends its requests through gidgethub | accepted | 2026-10-20 | amended by 0065 |
| [0007](0007-tests-double-only-process-edges.md) | Tests double only process edges, through seams | superseded | 2026-10-20 | superseded by 0056 |
| [0008](0008-argo-workflows-run-the-roadmap-jobs-after-a-measured-go.md) | Argo Workflows runs the roadmap Service's queued and scheduled work, after a measured go | superseded | 2026-10-23 | superseded by 0052; amended by 0021 |
| [0009](0009-one-webhook-router-delivers-each-event-to-the-consumers-subscribed-to-it.md) | One webhook router verifies each sender its own way and delivers each event to the consumers subscribed to it | superseded | 2026-10-23 | superseded by 0077; amended by 0021, 0049 |
| [0010](0010-openspec-is-the-spec-and-change-proposal-layer.md) | OpenSpec is the spec and change-proposal layer | superseded | 2026-10-23 | superseded by 0062; amended by 0012 |
| [0011](0011-releases-come-from-trunk-towncrier-uv-and-semver-tags-instead-of-a-bespoke-cut.md) | Releases come from trunk, and towncrier, uv and semver tags replace the bespoke cut | superseded | 2026-10-23 | superseded by 0012 |
| [0012](0012-releases-are-derived-by-release-please-from-trunk-and-milestones-are-planning-buckets.md) | Releases are derived by release-please from trunk, and milestones are planning buckets | superseded | 2026-10-23 | supersedes 0011; superseded by 0013; amends 0001, 0004, 0010; amended by 0025 |
| [0013](0013-releases-use-release-please-as-it-ships-and-agents-stay-out.md) | Releases use release-please as it ships, and agents stay out of them | superseded | 2026-10-23 | supersedes 0012; superseded by 0050; amended by 0040 |
| [0014](0014-required-checks-gate-the-merge-and-the-pre-push-hook-runs-the-fast-static-checks.md) | The required checks of `main` gate the merge, and the pre-push hook runs only the fast static checks | superseded | 2026-10-24 | superseded by 0043; amends 0004 |
| [0015](0015-roadmap-jobs-act-as-a-github-app-on-the-personal-account.md) | Roadmap jobs act as a GitHub App on the personal account | superseded | 2026-10-28 | supersedes 0002; superseded by 0059 |
| [0016](0016-labels-hold-the-roadmap-items-fields.md) | Labels hold the roadmap Item's fields, and no roadmap job reads or writes a project board | superseded | 2026-10-28 | superseded by 0042; amends 0001, 0002, 0003 |
| [0017](0017-each-subscribed-webhook-event-runs-the-update-scoped-to-it.md) | Each subscribed webhook event runs the update scoped to it, and the poll reconciles | superseded | 2026-10-28 | supersedes 0003; superseded by 0077; amended by 0021 |
| [0018](0018-a-sandboxed-read-only-run-tool-for-the-planner.md) | A sandboxed read-only run tool for the planner | superseded | 2026-11-07 | superseded by 0061 |
| [0019](0019-a-decision-step-asks-jev-short-closed-questions-about-evidence-that-tools-extract.md) | A decision step asks Jev short closed questions about evidence that tools extract | superseded | 2026-11-09 | superseded by 0044; amended by 0020 |
| [0020](0020-a-decision-point-is-a-unit-of-a-workflow-with-a-resolver-chain-and-a-rule-goes-before-a-decision-model.md) | A decision point is a unit of a workflow with a resolver chain, and a rule goes before a decision model | superseded | 2026-11-10 | superseded by 0044; amends 0019; amended by 0023 |
| [0021](0021-the-roadmap-service-is-a-webhook-router-cluster-pods-run-the-roadmap-jobs-and-valkey-holds-their-shared-state.md) | The roadmap Service is a webhook router, cluster pods run the roadmap jobs, and Valkey holds their shared state | superseded | 2026-11-11 | supersedes 0003; superseded by 0047, 0048, 0049; amends 0008, 0009, 0017; amended by 0023 |
| [0022](0022-one-repository-reference-names-the-objects-labels-and-keys-of-each-repository.md) | One repository reference names the objects, labels and keys of each repository | accepted | 2026-11-11 | amended by 0023 |
| [0023](0023-the-project-brain-is-a-derived-index-in-two-cache-tiers-and-two-scheduled-runs-keep-it.md) | The project brain is a derived index in two cache tiers, and two scheduled runs keep it | superseded | 2026-11-11 | superseded by 0071, 0072; amends 0020, 0021, 0022; amended by 0025, 0047, 0048 |
| [0024](0024-the-project-owns-its-design-tokens-in-the-dtcg-format-and-style-dictionary-builds-them.md) | The project owns its design tokens in the DTCG format, and Style Dictionary builds them | accepted | 2026-11-12 | amended by 0075 |
| [0025](0025-generated-documents-stay-in-git-and-the-project-brain-cites-them.md) | Generated documents stay in git, and the project brain cites them | accepted | 2026-11-11 | amends 0012, 0023; amended by 0048, 0072 |
| [0026](0026-github-settings-are-opentofu-code-the-owner-applies.md) | GitHub settings are OpenTofu code the owner applies | accepted | 2026-11-15 | amended by 0032, 0035, 0041 |
| [0027](0027-dependency-updates-come-from-self-hosted-renovate.md) | Dependency updates come from self-hosted Renovate | superseded | 2026-11-16 | superseded by 0060; amended by 0032 |
| [0028](0028-a-research-agent-composes-open-tools-and-a-research-index.md) | A research agent composes open tools and a research index | superseded | 2026-11-17 | superseded by 0066; amended by 0045 |
| [0029](0029-the-roadmap-service-serves-a-read-only-api.md) | The roadmap Service serves a read-only API | accepted | 2026-11-17 | - |
| [0030](0030-roadmap-steps-run-their-agent-apart-from-the-app-key.md) | Roadmap steps run their agent apart from the App key | superseded | 2026-11-21 | superseded by 0061; amended by 0036 |
| [0031](0031-review-scanners-run-in-the-runner-pod.md) | Review scanners run in the runner pod | superseded | 2026-11-21 | superseded by 0076 |
| [0032](0032-infrastructure-templates-live-in-four-homes.md) | Infrastructure templates live in four homes | accepted | 2026-11-21 | amends 0026, 0027; amended by 0041, 0063 |
| [0033](0033-service-secrets-come-from-external-secrets-operator.md) | Service Secrets come from External Secrets Operator | accepted | 2026-11-21 | - |
| [0034](0034-the-object-store-is-seaweedfs-with-its-operator.md) | The object store is SeaweedFS with its operator | accepted | 2026-11-21 | - |
| [0035](0035-the-onboard-command-owns-the-repository-settings.md) | The onboard command owns the repository settings | superseded | 2026-11-22 | superseded by 0041; amends 0026 |
| [0036](0036-the-stage-agent-runs-stock-coder-and-publish-checks.md) | The stage agent runs stock Coder, and publish checks | superseded | 2026-11-23 | superseded by 0061; amends 0030 |
| [0037](0037-tool-commands-mirror-and-pass-through-options.md) | Tool commands mirror and pass through options | superseded | 2026-11-12 | superseded by 0074 |
| [0038](0038-owner-decisions-on-what-agents-may-do.md) | Owner decisions on what agents may do | accepted | 2026-11-05 | - |
| [0039](0039-homepage-is-the-cluster-start-page.md) | Homepage is the cluster start page | superseded | 2026-11-25 | superseded by 0080 |
| [0040](0040-renovate-pins-product-refs-to-release-tags.md) | Renovate pins product refs to release tags after cutover | superseded | 2026-11-25 | superseded by 0060; amends 0013 |
| [0041](0041-opentofu-holds-the-repository-settings.md) | OpenTofu holds the repository settings that the provider can hold | accepted | 2026-11-28 | supersedes 0035; amends 0026, 0032; amended by 0046, 0063 |
| [0042](0042-issues-labels-and-body-records-hold-roadmap-state.md) | Issues, labels, and body records hold roadmap state | accepted | 2026-11-29 | supersedes 0001, 0016 |
| [0043](0043-required-checks-and-main-ruleset-gate-merges.md) | Required checks and main ruleset gate merges | accepted | 2026-11-29 | supersedes 0004, 0014 |
| [0044](0044-the-decision-model-holds-rules-and-a-resolver-chain.md) | The decision model holds rules and a resolver chain | accepted | 2026-11-29 | supersedes 0019, 0020 |
| [0045](0045-page-text-comes-from-a-playwright-browser-server.md) | Page text comes from a Playwright browser server | accepted | 2026-12-01 | amends 0028 |
| [0046](0046-an-agent-applies-the-github-settings-root-after-the-merge.md) | An agent applies the GitHub settings root after the merge | accepted | 2026-12-03 | amends 0041; amended by 0063 |
| [0047](0047-valkey-keys-are-coordination-keys-or-cache-keys.md) | Valkey keys are coordination keys or cache keys | accepted | 2026-12-03 | supersedes 0021; amends 0023; amended by 0068, 0069 |
| [0048](0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md) | Job limits are settings with soft caps and hard ceilings | accepted | 2026-12-03 | supersedes 0021; amends 0023, 0025 |
| [0049](0049-roadmap-jobs-run-in-pods-and-due-jobs-names-due-work.md) | Roadmap jobs run in pods, and due_jobs names due work | accepted | 2026-12-03 | supersedes 0021; amends 0009; amended by 0057 |
| [0050](0050-release-please-drafts-and-auto-merges-releases.md) | Release-please drafts releases and release-merge arms auto-merge | superseded | 2026-12-04 | supersedes 0013; superseded by 0067 |
| [0051](0051-open-tools-own-child-stops-retries-subtasks-deadlines.md) | Open tools own child stops, retries, sub-tasks and deadlines | accepted | 2026-12-04 | - |
| [0052](0052-argo-workflows-is-the-engine-of-the-roadmap-jobs.md) | Argo Workflows is the engine of the roadmap jobs | accepted | 2026-12-05 | supersedes 0008 |
| [0053](0053-review-findings-come-from-tools-sandbox-checked-facts.md) | Review findings come from tools, sandbox and checked facts | accepted | 2026-12-05 | supersedes 0005 |
| [0054](0054-zensical-builds-the-docs-site-through-github-pages.md) | Zensical builds the docs site through GitHub Pages | accepted | 2026-12-05 | - |
| [0055](0055-agent-claims-from-the-service-and-duplicate-closes.md) | Agent claims from the Service and duplicate closes | accepted | 2026-12-05 | - |
| [0056](0056-tests-double-edges-and-ratchet-programs.md) | Tests double edges and ratchet live programs | accepted | 2026-12-05 | supersedes 0007 |
| [0057](0057-ready-mark-uses-checks-draft-readiness-and-verdict.md) | Ready mark needs passed checks and draft readiness | accepted | 2026-12-06 | amends 0049 |
| [0058](0058-related-items-share-one-pull-request.md) | Related items share one pull request | accepted | 2026-12-06 | - |
| [0059](0059-github-app-token-sets-and-write-guards.md) | GitHub App token sets and write guards | accepted | 2026-12-06 | supersedes 0015 |
| [0060](0060-self-hosted-renovate-updates-each-pin-in-its-manifest.md) | Self-hosted Renovate updates each pin in its manifest | accepted | 2026-12-04 | supersedes 0027, 0040; amended by 0063 |
| [0061](0061-agent-containers-hold-no-github-credential.md) | Agent containers hold no GitHub credential | accepted | 2026-12-04 | supersedes 0018, 0030, 0036 |
| [0062](0062-openspec-changes-plan-each-item.md) | OpenSpec changes plan each item | accepted | 2026-12-08 | supersedes 0010 |
| [0063](0063-five-repositories-form-a-strict-dependency-dag.md) | Five repositories form a strict dependency DAG | accepted | 2026-12-08 | amends 0032, 0041, 0046, 0060 |
| [0064](0064-public-ingress-uses-an-isolated-cloudflare-plane.md) | Public ingress uses an isolated Cloudflare plane | accepted | 2026-12-10 | amended by 0078, 0079 |
| [0065](0065-retry-5xx-on-safe-writes-and-keep-short-last-pages.md) | Retry 5xx on safe writes, keep short pages | superseded | 2026-12-10 | superseded by 0070; amends 0006 |
| [0066](0066-research-tools-use-qdrant-and-scoped-tokens.md) | Research tools use Qdrant and collection-scoped tokens | accepted | 2026-12-10 | supersedes 0028 |
| [0067](0067-release-please-arms-auto-merge-without-a-poller.md) | Release-please arms auto-merge without a scheduled poller | accepted | 2026-12-11 | supersedes 0050 |
| [0068](0068-releases-of-the-roadmap-service-wait-for-the-store-sentinel.md) | Releases of the roadmap Service wait for the store sentinel | deprecated | 2026-12-12 | amends 0047 |
| [0069](0069-the-incident-step-runs-outside-the-service-rounds.md) | The incident step runs outside the Service rounds | accepted | 2026-12-12 | amends 0047 |
| [0070](0070-retry-a-truncated-reply-after-a-read-back.md) | Retry a truncated reply after a read-back | accepted | 2026-12-12 | supersedes 0065 |
| [0071](0071-the-check-reads-a-brain-digest-through-two-cache-tiers.md) | The check reads a brain digest through two cache tiers | accepted | 2026-12-13 | supersedes 0023 |
| [0072](0072-agents-keep-a-hosted-shared-project-brain-in-valkey-roadmap.md) | Agents keep a hosted shared project brain in valkey-roadmap | accepted | 2026-12-13 | supersedes 0023; amends 0025 |
| [0073](0073-retrieval-stack.md) | Retrieval uses Qdrant hybrid search, Qwen3, and TEI reranking | accepted | 2026-12-14 | - |
| [0074](0074-tool-commands-mirror-options-with-policy-guarded-pr-merge.md) | Tool commands mirror options with policy-guarded pr merge | accepted | 2026-12-14 | supersedes 0037 |
| [0075](0075-vue-hummingbird-and-openui-build-web-uis.md) | Vue, Hummingbird, and OpenUI build web UIs | accepted | 2026-12-14 | amends 0024 |
| [0076](0076-review-scanners-run-in-a-scan-job.md) | Review scanners run in a scan Job | superseded | 2026-12-15 | supersedes 0031; superseded by 0081 |
| [0077](0077-the-router-creates-roadmap-units-from-github-deliveries.md) | The router creates roadmap units from GitHub deliveries | accepted | 2026-12-16 | supersedes 0009, 0017 |
| [0078](0078-agentgateway-serves-http-routes-through-gateway-api.md) | agentgateway serves HTTP routes through the Gateway API | accepted | 2026-12-19 | amends 0064; amended by 0079 |
| [0079](0079-public-routes-bound-a-client-by-time-and-rate.md) | Public routes bound a client by time and rate | accepted | 2026-12-20 | amends 0078, 0064 |
| [0080](0080-vue-start-page-is-the-cluster-start-page.md) | The Vue start page is the cluster start page | accepted | 2026-12-22 | supersedes 0039 |
| [0081](0081-cluster-reviews-start-no-static-scanner.md) | Cluster reviews start no static scanner | accepted | 2026-12-24 | supersedes 0076 |
| [0082](0082-agent-pods-reach-named-hosts-through-a-proxy.md) | Agent pods reach named hosts through a proxy | accepted | 2026-12-26 | - |
| [0083](0083-technoscaper-draws-the-pictures-of-the-projects.md) | Technoscaper draws the pictures of the projects | proposed | 2026-12-30 | - |

<!-- ADR_INDEX_END -->
