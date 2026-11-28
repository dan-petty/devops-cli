# `devops pr`

GitHub Pull Request workflows and reviews.

## Commands

## `devops pr list`

**List pull requests with base targeting and review status.**

```bash
devops pr list [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--state`, `-s` | `string` | `open` | Filter by state (open, closed, merged, all). |
| `--limit`, `-n` | `integer` | `30` | Maximum number of items to return or display. |
| `--search`, `-S` | `string` | - | Filter pull requests with search query. |
| `--head`, `-H` | `string` | - | Filter pull requests by head branch. |
| `--base`, `-B` | `string` | - | Filter pull requests by base branch. |
| `--json` | `string` | - | Output JSON with the specified fields (comma-separated). |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr view`

**View details of a pull request.**

```bash
devops pr view [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--comments`, `-c` | `boolean` | - | View pull request comments. |
| `--json` | `string` | - | Output JSON with the specified fields (comma-separated). |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr status`

**Show status of relevant pull requests.**

```bash
devops pr status [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--json` | `string` | - | Output JSON with the specified fields (comma-separated). |
| `--jq`, `-q` | `string` | - | Filter JSON output using a jq expression. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr checks`

**Check remote CI quality gate status on a pull request.**

```bash
devops pr checks [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr evidence`

**Post the check results of a pull request as one comment: the head commit, a table of the checks with their conclusion and link, the fail-to-pass run of a fix, and the skipped checks. Every number comes from GitHub. A new head commit updates the comment.**

```bash
devops pr evidence [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--attribution` | `string` | - | A paragraph for the end of the comment. Repeat the option for more. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr wait`

**Wait until the checks of a PR settle, then name every blocker of its merge.**

Wait until the checks of a PR settle, then name every blocker of its merge.

While a check runs or a Copilot review is active, it waits. Then it reports the blockers of
the merge-readiness verdict and of its review gate (requested changes, Copilot's review, an
approval of the head with --require-reviews). A merged or closed PR stops the wait at once.
Exit 0: ready, or merged; 1: a check failed or could not be read; 2: another blocker, or
closed without a merge; 3: the timeout passed first.

```bash
devops pr wait [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | No | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--interval`, `-i` | `integer` | `60` | Polling interval in seconds between check queries. |
| `--timeout`, `-t` | `integer` | `600` | Maximum time in seconds to wait for checks and reviews. |
| `--settle-timeout`, `-s` | `integer` | `60` | Grace period in seconds to allow Copilot review sessions to initialize. |
| `--require-reviews` / `--no-require-reviews` | `boolean` | `True` | Wait for active Copilot review sessions to conclude and check for unresolved threads. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr monitor`

**Wait until the checks of a PR settle, then name every blocker of its merge.**

Wait until the checks of a PR settle, then name every blocker of its merge.

While a check runs or a Copilot review is active, it waits. Then it reports the blockers of
the merge-readiness verdict and of its review gate (requested changes, Copilot's review, an
approval of the head with --require-reviews). A merged or closed PR stops the wait at once.
Exit 0: ready, or merged; 1: a check failed or could not be read; 2: another blocker, or
closed without a merge; 3: the timeout passed first.

```bash
devops pr monitor [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | No | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--interval`, `-i` | `integer` | `60` | Polling interval in seconds between check queries. |
| `--timeout`, `-t` | `integer` | `600` | Maximum time in seconds to wait for checks and reviews. |
| `--settle-timeout`, `-s` | `integer` | `60` | Grace period in seconds to allow Copilot review sessions to initialize. |
| `--require-reviews` / `--no-require-reviews` | `boolean` | `True` | Wait for active Copilot review sessions to conclude and check for unresolved threads. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr edit`

**Edit pull request base branch, title, body, or milestone.**

```bash
devops pr edit [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--base`, `-B` | `string` | - | Change the base branch for this pull request. |
| `--title`, `-t` | `string` | - | Set the new title. |
| `--body`, `-b` | `string` | - | Set the new body. |
| `--body-file`, `-F` | `filename` | - | Read the body text from file (or - for stdin). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--milestone`, `-m` | `string` | - | Set the milestone for this pull request. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr describe`

**Print the title and the body of the pull request that delivers an issue. The first line is the title, then a blank line, then the body.**

```bash
devops pr describe [OPTIONS] <issue>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<issue>` | `integer` | Yes | Number of the issue that the pull request closes. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--summary`, `-s` | `string` | - | Summary of the title, at most 60 characters (an emoji counts as two): what the change does. The command never cuts it. |
| `--why` | `string` | - | Text of the body: what the change does, and why. The section Why of the proposal when omitted. |
| `--attribution` | `string` | - | A paragraph for the end of the body, after the Change line. Repeat the option for more. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr create`

**Open a draft pull request, into the default branch unless --base names another.**

Open a draft pull request, into the default branch unless --base names another.

It opens the pull request from the branch of the checkout, or from the branch that --head
names. With --repo and --head, a checkout of one repository opens a pull request in another.
Every pull request opens as a draft. devops pr ready is the only way to mark it ready for
review. It sets the Status of the roadmap item the pull request closes to In Progress. It also
adds the labels that the Conventional Commit title gives, as intake does: fix(ai) gives type/bug
and scope/ai.

It opens nothing when the title or the body breaks the form of CONTRIBUTING.md section 4: a
Conventional Commit title with a summary of at most 60 characters (an emoji counts as two)
and a scope that .github/labels.yml declares, and a body that ends with Closes #\<issue\> and the
Change line, with at most 1,000 characters of text above Closes. devops pr describe builds a
title and a body in that form. The rules of the body apply where the base branch holds
openspec/config.yaml. In another repository, the command does not check the body.

```bash
devops pr create [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--title`, `-t` | `string` | - | Title for the item or entity. |
| `--body`, `-b` | `string` | - | Body or description text. |
| `--body-file`, `-F` | `filename` | - | Read the body text from file (or - for stdin). |
| `--base`, `-B` | `string` | - | Base branch of the pull request; the repository's default branch when omitted. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--head`, `-H` | `string` | - | Branch that holds the commits of the pull request; the branch of the checkout when omitted. Give it with --repo to open a pull request in another repository. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr ready`

**Mark a draft pull request as ready for review once draft readiness allows it.**

Mark a draft pull request as ready for review once draft readiness allows it.

It exits 1 for a refusal and 8 while a check runs. `gh pr checks` reads the checks. A head
commit with no check waits for one, unless the rules of the base branch require no check.
Then the command says so and marks the pull request ready with no --force. For an implement pull request, it names each unticked task
group. Every other blocker of the merge-readiness verdict prints as a warning. --force skips
the readiness check. It sets the Status of the roadmap item the pull request closes to In
Review.

```bash
devops pr ready [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--monitor`, `-m` | `boolean` | - | Automatically transition to monitoring checks and reviews after marking ready. |
| `--force`, `-f` | `boolean` | - | Bypass failing check verification and force ready status |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr diff`

**View diff of a pull request.**

```bash
devops pr diff [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--color` | `string` | `auto` | Whether to colorize diff (always, never, auto). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr close`

**Close a pull request.**

```bash
devops pr close [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--comment`, `-c` | `string` | - | Comment text to include when closing the pull request. |
| `--delete-branch`, `-d` | `boolean` | - | Delete remote topic branch upon closing. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr comment`

**Post a comment on a pull request.**

```bash
devops pr comment [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--body`, `-b` | `string` | - | Comment text to post. |
| `--body-file`, `-F` | `string` | - | Read comment text from a file (or - for stdin). |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr check-readiness`

**Validate PR merge readiness: conflicts, draft state, checks, review threads, grounding
and draft readiness.**

Validate PR merge readiness: conflicts, draft state, checks, review threads, grounding
and draft readiness.

Grounding applies where the base holds openspec/changes/. The PR targets the default branch.
It closes exactly one issue, an open issue of its own repository that holds a priority/*
label: a roadmap item. GitHub closes that issue when the PR merges. The PR
adds openspec/changes/archive/\<date\>-\<issue\>-\<slug\>/, which uv run devops openspec archive
writes for that issue's change. Only that archive writes openspec/specs/ and
openspec/changes/archive/. An implement pull request must have every task group ticked.

```bash
devops pr check-readiness [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | No | PR number to verify (defaults to current branch PR) |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--allow-draft` | `boolean` | - | Report a draft pull request as ready; GitHub still refuses to merge one. |
| `--allow-pending-checks` | `boolean` | - | Treat checks that are still running as acceptable rather than blocking. |
| `--allow-blocked-state` | `boolean` | - | Allow mergeable_state 'blocked' (e.g. when executing within CI while checks/approvals are pending) |
| `--auto-resolve` | `boolean` | - | Automatically resolve review discussion threads that have received a reply from someone other than the thread opener. |
| `--allow-replied-threads` | `boolean` | - | Treat review discussion threads that have received a reply from someone other than the thread opener as addressed rather than blocking. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr update`

**Merge the base branch into a pull request only when a required check failed on its head.**

```bash
devops pr update [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Number of the pull request to update. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--expected-head-sha` | `string` | - | Expected SHA of the pull request's HEAD ref for optimistic locking. |
| `--dispatch-ci` | `boolean` | - | Dispatch the ci.yml workflow on the head branch after updating. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr hardening-report`

**Audit merged defect pull requests for guardrail additions to declared hardening surfaces.**

```bash
devops pr hardening-report [OPTIONS]
```

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--pr` | `integer` | - | Audit a specific pull request by number. |
| `--fail-on-missing` | `boolean` | - | Exit with non-zero exit code if hardening is missing on any audited defect pull request. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--limit`, `-n` | `integer` | `100` | Maximum number of merged PRs to inspect |
| `--format`, `-f` | `string` | `table` | Output format (table, json) |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---

## `devops pr threads`

```bash
devops pr threads COMMAND [ARGS]...
```

### `devops pr threads list`

**List PR review discussion threads, file locations, and comments.**

```bash
devops pr threads list [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--unresolved-only`, `-u` | `boolean` | - | Filter to display only unresolved review discussion threads. |
| `--format`, `-f` | `string` | `table` | Output format type (table, json, yaml, markdown). |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops pr threads reply`

**Post an in-thread reply to a PR review discussion thread.**

```bash
devops pr threads reply [OPTIONS] <thread_id> <body>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<thread_id>` | `string` | Yes | Review thread GraphQL ID (e.g. PRRT_...). |
| `<body>` | `string` | Yes | Reply message text to append directly to the review thread. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops pr threads resolve`

**Programmatically mark one or more PR review discussion threads as resolved.**

```bash
devops pr threads resolve [OPTIONS] <thread_ids>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<thread_ids>` | `string` | Yes | One or more review thread GraphQL IDs to resolve. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--without-reply`, `-w` | `boolean` | - | Force resolution of review threads even if they lack a reply from someone other than the thread opener. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops pr threads unresolve`

**Reopen a previously resolved PR review discussion thread.**

```bash
devops pr threads unresolve [OPTIONS] <thread_id>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<thread_id>` | `string` | Yes | Review thread GraphQL ID (e.g. PRRT_...). |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

### `devops pr threads resolve-all`

**Resolve all or replied review discussion threads for a pull request.**

```bash
devops pr threads resolve-all [OPTIONS] <number>
```

**Arguments:**

| Argument | Type | Required | Description |
|---|---|---|---|
| `<number>` | `integer` | Yes | Pull request number. |

**Options:**

| Option / Flag | Type | Default | Description |
|---|---|---|---|
| `--only-replied` / `--all` | `boolean` | `True` | Only resolve threads that have received a reply from someone other than the thread opener. |
| `--repo`, `-R` | `string` | - | Target repository in OWNER/REPO format. |
| `--dry-run` | `boolean` | - | Preview execution plan without mutating external state. |

---
