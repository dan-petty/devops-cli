# Proposal

## Why

`devops k8s validate-policy` and `devops k8s validate` still report success for input that the tool did not check, and one violation message breaks the table (#11462). #11450 in #11303 (both closed) corrected the reports and the exit codes of the two commands; a review after that merge found five cases that remain. Each is present in this checkout (`main` at `42ca0fb93`, kubeconform 0.8.0 on PATH, `kyverno` and `opa` not on PATH), and each is proved below in Feasibility.

## What Changes

- OPA policy evaluation reads the manifest file into YAML documents and runs its queries once for each document, giving the document to `opa eval --input` in a file of its own. A document that gets no rule result is an error, also when another document gives one. An empty manifest file, a file that is not readable, and a file whose YAML does not parse are errors that name the file. A manifest that is not a regular file is an error. `src/devops_cli/k8s/policy.py` (`_opa_rule_results`).
- Rego package discovery decodes each `.rego` file as UTF-8 with byte order mark handling (`utf-8-sig`), so a BOM before `package k8s` no longer hides the package name. A `.rego` file that is readable and declares no package name that the discovery can read is an error that names the file, instead of a silent skip. A data path that is not a `.rego` file keeps the fallback query `data.deny`. `src/devops_cli/k8s/policy.py` (`_opa_package_names`).
- `build_kyverno_validate_cmd` passes `-v 0` to `kyverno apply`, so Kyverno writes `Non-fatal parsing error for single document` to stderr for a policy document that it cannot parse. `_rule_results_of_run` reads the stderr of the run and raises a `KubernetesError` that carries the parser text when stderr holds that text, also when Kyverno exits 0. `src/devops_cli/config/commands.py`, `src/devops_cli/k8s/policy.py`.
- `_is_unparseable_yaml` treats a file with `{{` and `}}` as a Helm template only when it lies below the `templates` directory of a chart, which is a directory with a `Chart.yaml`. An Argo template or an alert rule that holds `{{` and does not parse then goes to kubeconform, and `devops k8s validate` fails on it. `src/devops_cli/security/kubeconform.py` (`_is_helm_template`).
- `format_k8s_policy_table` escapes the policy name, rule name, resource and message cells with `escape_text`, as `format_k8s_schema_table` does, so a message that holds `[/x]` renders as it is. The Status cell keeps its role markup. `src/devops_cli/output/formatters/tables.py`.
- Five regression tests, one for each case of #11462, in `tests/k8s/test_k8s_policy.py`, `tests/config/test_command_builders.py`, `tests/commands/test_k8s_validate.py` and `tests/output/test_output.py`, plus the unit test of `kubernetes_manifests` in `tests/security/test_security_kubeconform.py`. The Kyverno parse-error test reads the recorded stderr text of Kyverno 1.20.0 from a new fixture `tests/fixtures/kyverno/parse-error-stderr.txt`.
- A consumer observes the change: five behaviors of `devops k8s validate`, `devops k8s validate-policy` and their table output change, so the change carries spec deltas.
- Census of the two new guards:
  - Rego package guard: `git ls-files '*.rego'` prints 2 files, `.trivy/checks/configmap-size.rego` and `.trivy/ignore-builtin.rego`; `grep -n '^package'` gives `:17 package user.configmap_size` and `:4 package trivy`, so the guard accepts both. Neither file is read by `devops k8s validate-policy`.
  - Helm template rule: `git grep -l -e '{{' -- '*.yaml' '*.yml'` prints 65 tracked files. A probe of the rule `_is_unparseable_yaml` applies after the `{{` test (`yaml.safe_load_all` fails, and `yaml.compose_all` fails or shows a document with the key `apiVersion`) printed no file, so the new rule changes the classification of 0 of the 65 files and needs no allowlist.
- The change fits one pull request.
- Retained: the engine-unavailable error, the empty and unreadable report checks, the `data.deny` fallback for a policy path that is no `.rego` file, and the Helm templates of a chart.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `k8s-policy-validation`: the delta adds requirements for multi-document OPA evaluation, an empty manifest, a byte order mark in a Rego file, an unreadable Rego package name, `-v 0` in the Kyverno command, the Kyverno parse error on stderr, and escaping in the policy violation table.
- `k8s-validate`: the requirement `Unparseable YAML is reported as a finding` changes the condition for a Helm template from "holds `{{` and `}}`" to "holds `{{` and `}}` and lies below the `templates` directory of a chart".

## Impact

- Code: `src/devops_cli/k8s/policy.py`, `src/devops_cli/config/commands.py`, `src/devops_cli/security/kubeconform.py`, `src/devops_cli/output/formatters/tables.py`.
- Tests: `tests/k8s/test_k8s_policy.py`, `tests/config/test_command_builders.py`, `tests/commands/test_k8s_validate.py`, `tests/output/test_output.py`, `tests/security/test_security_kubeconform.py`, and the new fixture `tests/fixtures/kyverno/parse-error-stderr.txt`.
- No new dependency, option, setting, manifest or message catalog entry. No generated document changes.
- One existing test changes: `test_the_kyverno_command_builder_asks_for_a_policy_report` compares the command list exactly and gains `-v`, `0`.

## Feasibility

**Premise verdict:** holds

Each of the five causes of #11462 is in the tree of this checkout (`main` at `42ca0fb93`; #11450 merged at `78f82acfd`). The probes and their output:

- Case 1: `build_opa_eval_cmd` gives the manifest path to `--input` (`src/devops_cli/config/commands.py:332`), and `_opa_rule_results` (`src/devops_cli/k8s/policy.py:320-332`) runs it once per query. OPA 1.23.3 and Kyverno 1.20.0 are not on PATH in this checkout (`command -v opa kyverno` prints nothing, only `/usr/local/bin/kubeconform`), so the OPA and Kyverno results of the reproduction table of #11462 are the source for the behavior of those two versions. The command builder and the one-run-per-query loop are read here and match cause 1.
- Case 2: a probe over `_opa_package_names` printed `bom names: set() queries: ['data.deny']` for a folder whose `b.rego` holds a UTF-8 BOM before `package k8s`, and `split names: {'clean'} queries: ['data.clean.deny']` for a folder whose `a.rego` declares `package clean` and whose `b.rego` declares `package` and `k8s` on two lines. `_opa_package_name` (`src/devops_cli/k8s/policy.py:219`) matches one line, and `_opa_package_names` (`:258`) reads with `encoding="utf-8"` and skips a file that gives no name.
- Case 3: `_KYVERNO_UNAPPLIED_MARKERS` (`src/devops_cli/k8s/policy.py:27`) holds the two headings `Policies Skipped:` and `Invalid Policies:` only, and `parse_kyverno_output` (`:116-137`) reads `raw_stdout` alone. `_rule_results_of_run` (`:310`) passes `res.stdout` to the parser and reads `res.stderr` only in the unavailable and non-zero branches (`:304`, `:316`). `build_kyverno_validate_cmd` (`src/devops_cli/config/commands.py:305-318`) passes no verbosity option, so stderr holds no parser text by default, as the reproduction of #11462 records.
- Case 4: `kubeconform` 0.8.0 (`kubeconform -v` printed `v0.8.0`) reports the file that holds `{{ x }}` and `broken: [unclosed` as `alert.yaml statusError error unmarshalling resource: error converting YAML to JSON: yaml: line 2: did not find expected ',' or ']'`. In a folder with that file and a valid ConfigMap, `uv run --no-sync devops k8s validate /tmp/probe11462` printed no line for `alert.yaml`, and a probe printed `is_unparseable_yaml: False` and `manifests: ['ok.yaml']`. `_is_unparseable_yaml` (`src/devops_cli/security/kubeconform.py:115`) returns `False` for the text `{{` with `}}`.
- Case 5: rendering `format_k8s_policy_table` with the message `disallow [/x] label` raised `MarkupError closing tag '[/x]' at position 9 doesn't match any open tag`. The message cell of `format_k8s_policy_table` (`src/devops_cli/output/formatters/tables.py:603`) is the raw `getattr(rule, "message", "")`, while `format_k8s_schema_table` (`:571-573`) uses `escape_text`.
- The acceptance check that a test fails on `26b2fff6b` runs as the test-first step of each group of tasks: the commit `26b2fff6b` is not in this checkout (`git cat-file -e 26b2fff6b^{commit}` prints `fatal: Not a valid object name 26b2fff6b^{commit}`), and the five causes are the same at HEAD, as the probes above show. A test that fails at HEAD therefore fails at `26b2fff6b`.

## Existing Tool Considered

The alternatives check of 2026-12-25 in the body of #11462 records the verdict `none`, with no tool. It considered Conftest, which overlaps the existing OPA evaluation and covers none of the byte order mark, the Kyverno parse flag, the Helm folder rule or the Rich escaping. The change keeps the existing OPA, Kyverno, kubeconform and Rich wrappers. Written cost of building the replacement the issue's refine round measured: about 15,000 tokens and 3 hours, to add these five corrections to wrappers the project already owns.

Internal code the change deletes: none.
