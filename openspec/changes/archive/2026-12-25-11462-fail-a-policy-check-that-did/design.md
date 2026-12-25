# Design

## Context

See proposal.md for the motivation and the Feasibility section there for the probes of each cause.
The five corrections touch four modules that already own the behavior:

- `_opa_rule_results` (`src/devops_cli/k8s/policy.py:320-332`) runs one `opa eval` for each query
  and gives it the manifest path through `--input` (`src/devops_cli/config/commands.py:332`).
- `_opa_package_names` (`src/devops_cli/k8s/policy.py:258-272`) reads each `.rego` file with
  `encoding="utf-8"`, matches `package` on one line (`:219-232`) and skips a file that gives no
  name. `_opa_queries` (`:275-279`) falls back to `data.deny` when the set is empty.
  `validate_k8s_policy` passes `policy_path or manifest_path` as the data path (`:371`), so the
  data path can be a manifest file that is no `.rego` file.
- `_rule_results_of_run` (`src/devops_cli/k8s/policy.py:291-317`) gives only `res.stdout` to the
  parser (`:310`) and reads `res.stderr` only when the executable is missing (`:304`) and when the
  run exits non-zero with no result (`:316`).
- `_is_unparseable_yaml` (`src/devops_cli/security/kubeconform.py:92-124`) returns `False` for a
  file whose text holds `{{` and `}}` (`:115-116`).
- The message cell of `format_k8s_policy_table`
  (`src/devops_cli/output/formatters/tables.py:603`) is the raw
  `getattr(rule, "message", "")`; `format_k8s_schema_table` (`:571-573`) already calls
  `escape_text` on its cells (`src/devops_cli/output/markup.py:8`).

## Goals / Non-Goals

**Goals:**

- Fail the two commands on input that the engine did not read: a second YAML document, an empty
  manifest, a Rego file without a readable package name, an unparseable Kyverno policy document,
  and a broken manifest outside a Helm chart that holds `{{`.
- Render each rule text of the policy violation table as it is.
- Keep the existing error paths, the `data.deny` fallback of a non-Rego data path, and the Helm
  template exclusion for files under a `templates` directory.

**Non-Goals:**

- Name the document of a multi-document manifest in its rule result: the result shape stays
  `resource_name="input"` (`src/devops_cli/k8s/policy.py:158`), and a second document adds its own
  result row.
- Change `_KYVERNO_UNAPPLIED_MARKERS` (`src/devops_cli/k8s/policy.py:27`) or the stdout parser of
  a Kyverno report.
- Change the resource type or the schema of the JSON report of either command, the message catalog
  under `src/devops_cli/lang/`, or the generated documents.
- Add a dependency, an option or a setting.

## Decisions

### Evaluate each YAML document of a manifest through a file of its own

`_opa_rule_results` reads `input_path` first. It raises `KubernetesError` naming the path when the
path does not exist or is not a regular file, when the file cannot be read, when `yaml.compose_all`
raises `yaml.YAMLError` (the message carries the parser text), and when no document other than
`None` is in the file. It then keeps a `tempfile.TemporaryDirectory`, writes the source text of each
document to `document-<n>.yaml` in it, and for each document runs each query of
`_opa_queries` with `build_opa_eval_cmd(data_path=data_path, input_path=<document file>,
query=query)` through the existing `_rule_results_of_run`. Documents are the outer loop and queries
the inner loop. The results of all documents and queries are collected as they are today, so a
violating second document gives a `deny` result with status `fail` and the command exits 1
(`src/devops_cli/commands/k8s/security_audit.py:464-471`).

A document with no rule result is an error that names the number of the document, also when another
document gives a result: a policy with no `default deny := false` can judge a ConfigMap and say
nothing about a Pod. When a document violates the policy, the report with the violation comes first,
because it also fails the command.

Each document keeps its source text and the indent of its first line. A dump with `yaml.safe_dump`
would change a value such as `yes`, so the implementation does not use one. `YAML_SAFE_LOADER` finds
the documents, because the pure Python loader refuses a tab that OPA reads. A file that is JSON goes
to OPA as it is: the YAML loader refuses JSON escapes that OPA reads.

Reusing `--input` keeps the flag that the command builder already passes
(`src/devops_cli/config/commands.py:332`) and needs no new flag of `opa eval`. The file name is
fixed per index, so a test answer can read the document from the path after `--input` in the
recorded `ProcessCall.argv` (`tests/support/fakes/process.py:35-46`) during the call.

### Decode Rego files with BOM handling and raise on an unknown package name

`_opa_package_names` reads with `encoding="utf-8-sig"` and stops ignoring `OSError`: a file it
cannot read raises `KubernetesError` naming the path. After reading the file, when
`_opa_package_name` gave no name for any line of a path that ends in `.rego`, it raises
`KubernetesError(f"OPA policy file {path} declares no package name that policy evaluation can
read")`. The guard applies only to a path with the suffix `.rego`: `validate_k8s_policy` also
passes a manifest path as the data path (`src/devops_cli/k8s/policy.py:371`), and that path must
keep the fallback `data.deny` (`:279`). `_opa_package_name` reads the first line that is not empty
and not a comment, because Rego permits the declaration only there. A split declaration is reported,
not parsed. A folder whose name ends in `.rego` is not read.

### Ask Kyverno for its parser diagnostics and scan its stderr

`build_kyverno_validate_cmd` builds `[BIN_KYVERNO, "apply", "-v", "0", <policy path>, "--resource",
<manifest>, "--policy-report", "--output-format", "json"]`. `_rule_results_of_run` gains the keyword
parameter `stderr_error`, a function that returns the stderr line of an error or `None`. The Kyverno
call gives `_kyverno_parse_error`, and the OPA calls give none. The error is raised whatever the exit
code and whatever stdout holds.

A policy folder of a GitOps repository often holds a `kustomization.yaml`. Kyverno 1.20.0 writes the
same parse error for it, with the API group `kustomize.config.k8s.io`. Such a document is no policy, so
its line does not count, as in the kubeconform scan (#11463). A `kustomization.yaml` with no
`apiVersion` stays an error, because its text is the same as that of a policy with no `kind`.

`KubernetesError` from `validate_k8s_policy` leaves the command with a non-zero exit code, as
`test_cli_validate_policy_fails_when_engine_binary_is_missing`
(`tests/k8s/test_k8s_policy.py:284`) shows for the existing raises.

### Treat a manifest as a Helm template only under the `templates` directory of a chart

`_is_helm_template` replaces the text test of `_is_unparseable_yaml`. A file is a Helm template when
its text holds `{{` and `}}`, and a directory above it has the name `templates` and a `Chart.yaml`
beside it. Helm needs that `Chart.yaml` in each chart. The rule reads the directories above the file
and not the target, so `devops k8s validate chart`, `chart/templates` and one file give the same
answer. A `templates` directory outside a chart hides no broken manifest, and a file of a chart with
no `{{` still goes to kubeconform, as before.

### Escape the data cells of the policy violation table

`format_k8s_policy_table` wraps the policy name, rule name, resource and message in `escape_text`.
The Status cell keeps the markup that it builds itself (`[status.ok]` or `[status.error]`), which
`tests/output/test_output.py:1357` asserts, and the column headers are plain words.

### Exact error texts

Tests match these substrings; the implementer writes them as given:

- `OPA policy evaluation needs a manifest file: <path>` (missing path or not a regular file).
- `Manifest <path> is not valid YAML: <parser text>`.
- `OPA policy evaluation found no manifest document in <path>` (empty file or only empty
  documents).
- `OPA policy file <path> declares no package name that policy evaluation can read`.
- `Kyverno did not parse a policy document: <stderr line>`.

## Rejected alternatives

- `opa eval --stdin-input` with the document on stdin, instead of a document file: the flag is not
  verified in this checkout, because `command -v opa` prints nothing and only
  `/usr/local/bin/kubeconform` is on PATH, and `-v` printed `v0.8.0` for it. `--input` is the
  flag that `build_opa_eval_cmd` already passes (`src/devops_cli/config/commands.py:332`).
- Refuse a manifest file with more than one YAML document: it rejects a valid multi-resource
  manifest and checks none of its content (#11462, key questions).
- Skip a Rego file whose package name cannot be read: the probe printed
  `split names: {'clean'} queries: ['data.clean.deny']`, so the deny rule of `b.rego` is never
  queried and the Pod passes (#11462).
- Extend `_KYVERNO_UNAPPLIED_MARKERS` (`src/devops_cli/k8s/policy.py:27`) only: the markers are
  matched on stdout lines of `parse_kyverno_output` (`:128`), and `_rule_results_of_run` gives the
  parser `res.stdout` alone (`:310`).
- Rely on the Kyverno JSON report alone: the report holds no entry for a policy that Kyverno did
  not parse, and Kyverno exits 0 (#11462).
- Keep the `{{` and `}}` test of `_is_unparseable_yaml`: the probe printed
  `is_unparseable_yaml: False` and `manifests: ['ok.yaml']` for a file that kubeconform 0.8.0
  reports as `alert.yaml statusError error unmarshalling resource: error converting YAML to JSON`.
- Strip bracket sequences from a rule message before rendering: the probe raised
  `MarkupError closing tag '[/x]' at position 9 doesn't match any open tag`, and stripping changes
  the text that the policy engine wrote. `escape_text` is the helper of
  `src/devops_cli/output/markup.py:8` and `format_k8s_schema_table` already uses it
  (`src/devops_cli/output/formatters/tables.py:571-573`).

## Risks / Trade-offs

- Kyverno's verbosity flag: `kyverno` is not on PATH in this checkout, so `-v 0` rests on the
  reproduction of #11462 with Kyverno 1.20.0. If `kyverno apply --help` on a machine with that
  version shows a different option for the log level, the implementer keeps the stderr scan and
  the recorded stderr fixture and uses that option in `build_kyverno_validate_cmd` and in the
  command-builder test.
- A multi-document manifest produces one row per query for each document, so a clean two-document
  file reports two passing rows. This is a report count, not a pass for unchecked input.
- A `.rego` file below the policy folder that holds no `package` line is now an error, so a policy
  folder that also holds a Rego snippet fails. `git ls-files '*.rego'` prints 2 files and both
  declare a package (`:17 package user.configmap_size`, `:4 package trivy`), so no policy folder of
  this repository is affected.
- `_opa_package_names` now raises on an unreadable `.rego` file instead of ignoring it, so a
  policy folder with a file of another owner fails the command with the path in the message. That
  is a check of unread input and is the behavior the issue asks for.

## Open Questions

- The wording of the multi-document report: the `deny` result of a second document names the rule
  only. A later item that needs to name the document can add a field to `PolicyRuleResult`
  (`src/devops_cli/k8s/policy.py:36-44`) without a change to these requirements.
