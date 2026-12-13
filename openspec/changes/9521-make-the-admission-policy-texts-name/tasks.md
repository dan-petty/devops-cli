# Tasks

## 1. Wrap the 3 comment lines of the policy over 100 characters

Kind: manifests. Reads: `k8s/devops/roadmap-service/admissionpolicy.yaml`, `CONTRIBUTING.md`
(Quality limits). Changes: `k8s/devops/roadmap-service/admissionpolicy.yaml`.

- [ ] 1.1 Wrap the comment lines `:139` (101 characters), `:270` (103) and `:293` (101) of
  `k8s/devops/roadmap-service/admissionpolicy.yaml` at a space, so that each comment line has at
  most 100 characters. Move whole words to a new comment line at the indent `    # `. Keep every
  word, and change no CEL expression and no `message`. Leave line 16 (91 characters) as it is.
  - Verification: `$ awk '/^[[:space:]]*#/ && length > 100 { print FNR ":" length }' k8s/devops/roadmap-service/admissionpolicy.yaml` prints no line (on the base it prints `139:101`, `270:103` and `293:101`)
- [ ] 1.2 Prove that the manifest still renders and matches the schema of `ValidatingAdmissionPolicy`.
  - Verification: `$ uv run devops k8s lint k8s/devops`
  - Verification: `$ uv run pre-commit run kubeconform --hook-stage manual --all-files`

## 2. Name the 7 keys and the 3 Secrets in the scenario

Kind: documents. Reads: `openspec/specs/roadmap-stage/job/spec.md`,
`k8s/devops/roadmap-service/admissionpolicy.yaml`, `CONTEXT.md` (Spec). Changes:
`openspec/changes/9521-make-the-admission-policy-texts-name/specs/roadmap-stage/job/spec.md`, and
`openspec/specs/roadmap-stage/job/spec.md` through `openspec archive`.

- [ ] 2.1 Write `specs/roadmap-stage/job/spec.md` under the change folder. It starts with the
  heading `## MODIFIED Requirements`, then holds the whole requirement "The admission policy admits
  a stage Job of the Service with its own rules", copied from
  `openspec/specs/roadmap-stage/job/spec.md:19-32`. Rewrite only the scenario "A stage Job that
  breaks one rule": its `secretKeyRef` phrase names the 5 keys of Secret `devops-cli`
  (`DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_VALKEY_PASSWORD`,
  `VALKEY_SWEEP_PASSWORD`, `VALKEY_BRAIN_PASSWORD` and `VALKEY_AGENT_PASSWORD`), key `sweep` of
  Secret `valkey-roadmap-auth` and key `api-key` of Secret `devops-jobs-llm-key`, and it keeps the
  MCP server key as the example of a key that the rule refuses. Keep the requirement text and the
  other 2 scenarios as they are.
  - Verification: `$ openspec validate 9521-make-the-admission-policy-texts-name --strict`
- [ ] 2.2 Census the 7 keys in the delta and prove that the old phrases are gone.
  - Verification: `$ grep -n 'DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY.*DEVOPS_CLI_VALKEY_PASSWORD.*VALKEY_SWEEP_PASSWORD.*VALKEY_BRAIN_PASSWORD.*VALKEY_AGENT_PASSWORD.*sweep.*api-key' openspec/changes/9521-make-the-admission-policy-texts-name/specs/roadmap-stage/job/spec.md` prints one line, the `WHEN` line of the scenario "A stage Job that breaks one rule" (on the base the delta does not exist)
  - Verification: `$ ! grep -q -e 'a third key' -e 'another Secret' openspec/changes/9521-make-the-admission-policy-texts-name/specs/roadmap-stage/job/spec.md`

## 3. The gate of the repository

Kind: other. Reads: `.pre-commit-config.yaml`. Changes: none.

- [ ] 3.1 Run the lint target of the repository, which also runs `openspec validate --all --strict`.
  - Verification: `$ make lint`

## Workflow follow-up

- Archive the change as the last commit of the pull request, with `uv run devops openspec archive 9521-make-the-admission-policy-texts-name`. The archive writes `openspec/specs/roadmap-stage/job/spec.md` from the delta, then `openspec validate --all --strict` runs again.
- Pending an agent: after the merge, run on `origin/main` these four commands, in this order: `uv run devops k8s lint k8s/devops`; `awk '/^[[:space:]]*#/ && length > 100 { print FNR ":" length }' k8s/devops/roadmap-service/admissionpolicy.yaml`; `openspec validate --all --strict`; and `grep -n 'DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY.*DEVOPS_CLI_VALKEY_PASSWORD.*VALKEY_SWEEP_PASSWORD.*VALKEY_BRAIN_PASSWORD.*VALKEY_AGENT_PASSWORD.*sweep.*api-key' openspec/specs/roadmap-stage/job/spec.md`. Post in one comment on #9521 that the first three commands exit 0, the `awk` command prints no line, and the `grep` command prints one line, the `WHEN` line of the scenario "A stage Job that breaks one rule", which names the 7 keys of the 3 Secrets.
