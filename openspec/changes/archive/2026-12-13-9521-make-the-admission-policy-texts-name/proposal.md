# Proposal

## Why

#9521 asks the admission policy `roadmap-service-jobs`, the Admission policy text of
`docs/CLUSTER.md` and the scenario "A stage Job that breaks one rule" of
`openspec/specs/roadmap-stage/job/spec.md` to name each Secret key and each path that the policy
admits or pins.

The `valueFrom` rule admits 7 keys from 3 Secrets
(`k8s/devops/roadmap-service/admissionpolicy.yaml:204-224`):
`DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY`, `DEVOPS_CLI_VALKEY_PASSWORD`, `VALKEY_SWEEP_PASSWORD`,
`VALKEY_BRAIN_PASSWORD` and `VALKEY_AGENT_PASSWORD` of Secret `devops-cli`, key `sweep` of Secret
`valkey-roadmap-auth` and key `api-key` of Secret `devops-jobs-llm-key`. The runner rule pins
`DEVOPS_CLI_CONFIG` at `/config/devops-cli.yaml`, `DEVOPS_CLI_CONFIG_OVERRIDE` at
`/config/overrides.yaml` and `DEVOPS_CLI_DATA_DIR` at `/home/devops/.data`
(`k8s/devops/roadmap-service/admissionpolicy.yaml:153-169`).

Three of the four edits that the issue names are in the tree:

- The message of validation 12 names key `sweep` of Secret `valkey-roadmap-auth`
  (`k8s/devops/roadmap-service/admissionpolicy.yaml:225`).
- The Admission policy text of `docs/CLUSTER.md:91` names `DEVOPS_CLI_CONFIG`,
  `DEVOPS_CLI_CONFIG_OVERRIDE` and `DEVOPS_CLI_DATA_DIR`, and it says "the three paths".
- Comment line 16 of the policy has 91 characters.

Two edits are left. The scenario "A stage Job that breaks one rule" names the 3 Secrets but no key,
so a reader cannot tell which key the policy admits. The policy has 136 comment lines on
`origin/main`, and 3 of them have 101, 103 and 101 characters (`:150`, `:290` and `:316`), while the
other 133 have 100 or less. The issue asks for a comment line of at most 100 characters, so this
change wraps those 3 lines.

## What Changes

- Write the delta `specs/roadmap-stage/job/spec.md` under the change folder: a MODIFIED requirement
  "The admission policy admits a stage Job of the Service with its own rules" whose scenario "A
  stage Job that breaks one rule" names the 5 keys of Secret `devops-cli`, key `sweep` of Secret
  `valkey-roadmap-auth` and key `api-key` of Secret `devops-jobs-llm-key`. The change keeps the
  other 2 scenarios and the requirement text as they are. `openspec archive` writes the living
  spec `openspec/specs/roadmap-stage/job/spec.md` from the delta in the last commit of the pull
  request.
- Wrap the comment lines `:150`, `:290` and `:316` of
  `k8s/devops/roadmap-service/admissionpolicy.yaml` at 100 characters. The wrap keeps every word
  and changes no CEL expression and no `message`, so the policy object is unchanged.
- Take no edit to the message of validation 12 and no edit to `docs/CLUSTER.md`: both already name
  the key, the 3 variables and the 3 paths that the issue asks for. A second edit would repeat
  text that the tree holds.
- The change rewrites one scenario of a living requirement, so the delta is MODIFIED and not
  ADDED. The policy object keeps the text that a consumer reads, and no requirement is added for
  that text.

This change fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-stage/job`: the scenario "A stage Job that breaks one rule" of the requirement "The
  admission policy admits a stage Job of the Service with its own rules" names each key that the
  `secretKeyRef` rule admits and each of the 3 Secrets.

## Impact

- Spec: the new delta
  `openspec/changes/9521-make-the-admission-policy-texts-name/specs/roadmap-stage/job/spec.md`, and
  `openspec/specs/roadmap-stage/job/spec.md` through `openspec archive`.
- Manifest: `k8s/devops/roadmap-service/admissionpolicy.yaml`, 3 comment lines only.
- No code, no test, no dependency, no generated page and no other document. `docs/CLUSTER.md`
  keeps its text.
- #9514, the duplicate env entries of the same policy, keeps its own change and pull request. This
  change does not fix it.

## Feasibility

The premise was checked on the branch with `git` 2.55.0, `uv` 0.13.15, `openspec` 2.4.1 and
`python3` 3.15.3.

- `git log -1 --format='%h %ad' --date=short 78a8be3a7` prints `78a8be3a7 2026-12-12`. That commit
  adds the dry-run probe of the Service Job creates, and it carries the 3 edits of the issue that
  the tree holds: the message, the 2 phrases of the cluster document and the wrap of line 16. It
  also replaced the phrases "a third key" and "another Secret" of the scenario, and it named the 3
  Secrets there, but no key.
- `grep -n 'valkey-roadmap-auth' k8s/devops/roadmap-service/admissionpolicy.yaml` prints 4 lines.
  Line 225 is the message of validation 12, and it holds
  `DEVOPS_CLI_ROADMAP_STATE_PASSWORD from Secret valkey-roadmap-auth (key sweep)`.
- `grep -n -e 'the two paths' -e 'the three paths' -e 'DEVOPS_CLI_CONFIG_OVERRIDE' docs/CLUSTER.md`
  prints line 91 only. That line holds `DEVOPS_CLI_CONFIG`, `DEVOPS_CLI_CONFIG_OVERRIDE` and
  `DEVOPS_CLI_DATA_DIR` and the phrase `the three paths`. The phrase `the two paths` matches no
  line of the file.
- `grep -n -e 'a third key' -e 'another Secret' openspec/specs/roadmap-stage/job/spec.md` prints no
  line and exits 1.
- `awk '/^[[:space:]]*#/ && length > 100 { print FNR ":" length }'
  k8s/devops/roadmap-service/admissionpolicy.yaml` on `origin/main` prints `150:101`, `290:103` and
  `316:101`, and on the branch it prints no line. The command
  `awk '/^[[:space:]]*#/ { n++ } END { print n }'` on `origin/main` prints `136`, and line 16 has 91
  characters. The issue says that every other comment line has 100 or less; `origin/main` shows 3
  lines over 100. The set of the comment lines over 100 is those 3, so the change wraps them and
  leaves line 16 as it is.
- The 7 keys of the `valueFrom` rule come from a probe of the plan run:
  `python3 -c 'import re,pathlib;t=pathlib.Path("k8s/devops/roadmap-service/admissionpolicy.yaml").read_text();f=re.findall(r"secretKeyRef\.key in \[([^\]]*)\]",t)[0];k=re.findall(r"\"([^\"]+)\"",f)+re.findall(r"secretKeyRef\.key == \"([^\"]+)\"",t);print(len(k),k)'`
  prints `7 ['DEVOPS_CLI_SERVICE_GITHUB_APP_PRIVATE_KEY', 'DEVOPS_CLI_VALKEY_PASSWORD',
  'VALKEY_SWEEP_PASSWORD', 'VALKEY_BRAIN_PASSWORD', 'VALKEY_AGENT_PASSWORD', 'api-key', 'sweep']`.
- The requirement "The admission policy admits a stage Job of the Service with its own rules"
  exists in the living spec at `openspec/specs/roadmap-stage/job/spec.md:19-32`. No other active
  change modifies it: the changes `9200-classify-shell-exits-and-size-coder` and
  `9286-run-the-infra-plan-and-infra` modify the requirements "The rules read the series of the
  stage Jobs" and "The grades and the counter read the stage Jobs" of the same capability.

## Existing Tool Considered

The alternatives check of 2026-12-12 in the issue body gives the verdict `none` and names no tool:
no maintained tool generates or checks the text of a `ValidatingAdmissionPolicy` message, and the
searches returned unrelated pages. The change adds no code to build or keep. It writes one spec
scenario and wraps 3 comment lines: about 4 edits and under 1 hour, under 20k tokens. A generator of
its own that reads the policy and writes each message would cost about 200k tokens to build and
keep, and about 2 days, and no other item needs it. The change deletes no internal code.
