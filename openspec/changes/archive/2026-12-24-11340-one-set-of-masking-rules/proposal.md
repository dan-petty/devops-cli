# Proposal: #11340

## Why

The project has two lists of masking rules (#11340). `redact_text` in `src/devops_cli/security/sanitizer.py` has the main list. `sanitize_diff_output` in `src/devops_cli/ai/diff/difftastic.py` runs a second list, `_SECRET_PATTERNS`, before it calls the main one. The two lists use different names, labels and line rules. So a structural diff shows `[REDACTED_SECRET]` where each other text shows `password=<masked-password>`, and a change of one list does not reach the other.

## What Changes

- `src/devops_cli/ai/diff/difftastic.py` holds no masking rules. `sanitize_diff_output` calls `mask_secrets` only.
- The main list gets one rule for each name that ends in a credential word. The rule replaces the value only. The name, the separator and the quote marks stay, so a reader sees which setting the line holds, and a JSON text stays valid JSON.
- The rule leaves a count, a path, a variable, a template, a placeholder, a call and the name of a Kubernetes Secret as written. In code syntax it also leaves an unquoted name of the program.
- A shell script has data syntax, because an unquoted word in it is a literal value. `src/devops_cli/ai/analyze/scanner.py` takes the list of code languages from the main list and holds no copy.
- A rule finds a value at the start of a line in JSON text, where a line break is `\n`.
- The main list gets the formats of Slack, Google, npm and Grafana from the rules of gitleaks 8.30.1, and the value of Basic authentication.

## Capabilities

- Modified: `secret-masking` (the names of credentials, more formats, one list for a structural diff).

## Impact

- Code: `src/devops_cli/security/sanitizer.py`, `src/devops_cli/ai/diff/difftastic.py`, `src/devops_cli/ai/analyze/scanner.py`, `src/devops_cli/ai/analyze/__init__.py`, `src/devops_cli/commands/roadmap_items.py`
- Tests: `tests/security/test_secret_redaction.py`, `tests/security/test_redaction_properties.py`, `tests/ai/diff/test_difftastic.py`, `tests/commands/test_roadmap_registries.py`, `tests/review/test_review_syntax_masking.py`
- The label `[REDACTED_SECRET]` is no longer in the output. No other code reads it.
- A structural diff now follows the rules of the main list also where the second list masked more: a plain word after a colon (`password: correcthorse`), the name of a Kubernetes Secret in a manifest, a value on the line after its name, a name of a program with `_` (`client_secret = my_shared_secret`), a number after `token` or `bearer`, and a key format inside a longer word. `openspec/specs/secret-masking/spec.md` states these rules.
- In a JSON string with more than one line, the rules for `password` and `token` now end a value at the end of its line. So the next line stays, and a value of fewer than 8 characters stays as it does at the end of a line of a file. Before, `password=abc123\nstatus=ok` was masked together with the next line.
- The JSON and YAML key `registry_token` of `devops roadmap registries` becomes `text`, because its value is the text of a table and no credential.
- No option, setting or dependency changes. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- `mask_secrets('password = "correcthorse"')` gives `password=<masked-password>`, and `sanitize_diff_output` gives `[REDACTED_SECRET]` for the same line.
- The new and the old main list gave their results for each line of the Python sources and scripts (431,473 lines), the manifests (178,591 lines) and the documents (565,926 lines). Outside the lines with an invented credential, one line changes: the constant `INFRA_SSH_SECRET` of `src/devops_cli/k8s/cluster_job.py`, which holds the name of a Secret.
- 232,711 JSON documents of random characters, some with a cut document or a cut Python dictionary inside a string, are valid JSON after the mask, and a second pass changes none of them.
- 428,583 documents of 1 to 4 levels, each level in a string of the level above it, are valid JSON at each level after the mask.
- Of 210,722 JSON documents of parts that look like credentials, 50 are not valid JSON after the mask. In 38 of them a log cut a value with `''` in it (see the limits in `design.md`), and in 12 an older rule for `api_key` or for a URL is the cause (#11397, #11350). A second pass changes 25 of the documents.
- A log line of 90 characters takes 18.6 µs of processor time, and it took 16.5 µs before (the mean of 3 runs on a quiet host). The time grows with the length of the text and not faster, up to 1.28 million characters.

## Existing Tool Considered

The change measured these tools on 15 invented credential lines and 15 lines that only look like one:

| Tool | Credential lines found | Other lines left alone | Time for each line | Result |
| --- | --- | --- | --- | --- |
| detect-secrets (all default plugins) | 15 of 15 | 0 of 15 | 12 times the time of the main list | It reports too many lines, and it is too slow for each log record |
| gitleaks 8.30.1 (`stdin --redact`) | 13 of 15 | not measured | 7 s for each call, on a busy host | It is a program that prints a report and not the masked text |
| secretscreen 0.6.2 | not run | not run | not run | It reads pairs of a key and a value and not text, and its first release is of March 2026 |

So the change keeps the patterns of the project and takes the formats from the rules of gitleaks, which has maintainers. The rules file of gitleaks cannot be used as it is, because its patterns use the RE2 syntax, which `re` of Python refuses for a flag in the middle of a pattern. Cost: about 2,500 tokens of code and less than 1 day.
