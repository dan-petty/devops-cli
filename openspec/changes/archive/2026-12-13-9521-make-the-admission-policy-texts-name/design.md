# Design

## Context

See `proposal.md` - Why. The policy `roadmap-service-jobs`
(`k8s/devops/roadmap-service/admissionpolicy.yaml`) holds 136 comment lines on `origin/main`.
Validation 12 is the `valueFrom` rule at `:196-225`: its comment at `:196-203`, its expression at
`:204-224` and its message at `:225`. The runner env rule that pins the 3 paths is at `:153-169`.

The living spec `openspec/specs/roadmap-stage/job/spec.md:19-32` holds the requirement "The
admission policy admits a stage Job of the Service with its own rules" with 3 scenarios.
`CONTEXT.md:20` says that only `openspec archive` writes a living spec, from the spec deltas of the
change that it archives. `docs/CLUSTER.md:91` already names the 3 variables and the phrase "the
three paths".

No check of the repository reads the text of a manifest: the hooks `kubeconform`, `kube-linter` and
`openspec-validate` (`.pre-commit-config.yaml`) check the schema, the lint and the form of a spec.

## Goals / Non-Goals

**Goals:**

- The scenario "A stage Job that breaks one rule" names the 7 keys and the 3 Secrets that the
  `valueFrom` rule admits.
- Each comment line of the policy has at most 100 characters.
- The policy object keeps its content: no CEL expression and no `message` changes, so the object
  that Argo CD syncs is unchanged.

**Non-Goals:**

- Name each key in the message of validation 12. It names `sweep` (`:225`), the key that the issue
  asks for.
- Fix the duplicate env entries of #9514, which keeps its own change and pull request.
- Add a check that reads the policy text or the spec text.
- Edit `docs/CLUSTER.md`, which already names the 3 variables and the 3 paths.

## Decisions

### Decision 1: A MODIFIED requirement of `roadmap-stage/job`, written by the archive

The delta repeats the whole requirement block from
`openspec/specs/roadmap-stage/job/spec.md:19-32` under `## MODIFIED Requirements` and changes one
scenario. `openspec archive` then writes the living spec from the delta in the last commit of the
pull request. `CONTEXT.md:20` gives that rule: only `openspec archive` writes a living spec.

The requirement exists in the living spec, so MODIFIED is the operation. No other active change
modifies it: `9200-classify-shell-exits-and-size-coder` and `9286-run-the-infra-plan-and-infra`
modify the requirements "The rules read the series of the stage Jobs" and "The grades and the
counter read the stage Jobs" of the same capability, so the two changes do not collide with this
one.

### Decision 2: Name the keys in the existing scenario, and add no requirement for the message

The scenario already lists the rules that a refused stage Job breaks. The change replaces its
`secretKeyRef` phrase with the 7 keys beside their 3 Secrets and keeps the MCP server key as the
example of a key that the rule refuses. A reader then compares the policy expression at `:204-224`
with one sentence.

No requirement is added for the message of validation 12. The message already names `sweep`
(`:225`), which is the one key that the issue asks it to add, and no command of the repository
reads a message. A requirement for a text that no check reads states a claim that a reviewer can
break with no failure, and it duplicates the requirement that owns the rules of the policy.

### Decision 3: Wrap the 3 comment lines over 100 characters

The probe `awk '/^[[:space:]]*#/ && length > 100 { print FNR ":" length }'
k8s/devops/roadmap-service/admissionpolicy.yaml` on `origin/main` prints `150:101`, `290:103` and
`316:101` of the 136 comment lines. The other 133 lines and line 16 (91 characters) stay as they
are. The wrap moves whole words to a new comment line at the indent `    # `, so no word, no CEL
expression and no `message` changes.

The 3 lines are comments of the YAML document, not entries of the object: a YAML parser drops them,
so the `ValidatingAdmissionPolicy` object that Argo CD compares and syncs keeps its content. The
pull request therefore needs no acceptance of the live policy, and no `Pending a person` step stays
for the object.

### Decision 4: The commands that prove the work

- The policy text: the `awk` command prints no line, `uv run devops k8s lint k8s/devops` passes, and
  `uv run pre-commit run kubeconform --hook-stage manual --all-files` reports no error for the
  render of `k8s/devops`, which holds the file.
- The delta: `openspec validate 9521-make-the-admission-policy-texts-name --strict`.
- The living spec after the archive: a `grep` census that names the 7 keys on the line of the
  scenario, and `openspec validate --all --strict`.

## Rejected alternatives

- **Rewrite the message of validation 12 to name each of the 5 keys of Secret `devops-cli`.** The
  issue asks for key `sweep` only, and the message already names it (`:225`). The message is 540
  characters on that line, and no check reads it: longer text adds a second list that drifts from
  the CEL list at `:204-224` with no failure to show it.
- **Add a test that reads the policy text or the spec text.** `openspec/config.yaml:30` says that a
  scenario of a manifest names a validator command, and "never a test that reads the file: no test
  asserts a value of a manifest or a config file". `CONTRIBUTING.md:11` gives a document or a
  manifest no test.
- **Hand-edit `openspec/specs/roadmap-stage/job/spec.md`.** `CONTEXT.md:20` says that only
  `openspec archive` writes a living spec, and a later archive of the capability writes the file
  again from the deltas and would drop the edit.
- **Add an ADDED requirement for the text of the message.** It would repeat the requirement that
  owns the rules of the policy, and the change rewrites a scenario of that requirement, so the
  delta is MODIFIED.
- **Wrap line 16 of the policy.** It has 91 characters, so a wrap would split a comment line that
  the rule admits and would not make a finding pass.
- **Share the pull request with #9514.** The issue allows one pull request for both, but
  `openspec/config.yaml:8` makes one roadmap item one change and one pull request, and #9514 is a
  separate item.

## Risks / Trade-offs

- **A new key or Secret makes the scenario stale again.** No check reads the text, so the next
  change that adds a key must edit the scenario. The scenario names each key beside its Secret, and
  the tasks give the `grep` census that a reviewer runs after the archive.
- **A wrap can make a comment read wrong.** The wrap moves whole words to a new line at the same
  indent, and the diff changes 7 lines and adds 1. `kubectl kustomize` and the
  `kubeconform` hook prove that the file still parses and matches the schema.

## Migration Plan

None. The change edits a spec text and 3 comment lines of a manifest. It changes no object, no
setting and no command.

## Open Questions

None.
