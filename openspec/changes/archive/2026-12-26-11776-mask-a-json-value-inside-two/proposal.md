# Proposal: #11776

## Why

`redact_text` in `src/devops_cli/security/sanitizer.py` masks a value in quote marks by the key before it. It does this in a JSON document, and in a JSON document inside a string of another one. In a JSON document inside two strings, the rule reads no key, so the value stays readable (#11776). This text occurs when a log line in JSON holds a reply in JSON, and the reply holds the arguments of a tool call as a JSON string. The spec `openspec/specs/secret-masking/spec.md` records the limit: "A JSON document two strings deep SHALL stay valid, and the rule does not read its keys."

## What Changes

- `redact_text` reads the keys of a JSON document that two or more strings hold. It decodes a string that holds a JSON document, masks the decoded text with the rules it already uses, and encodes the result as a JSON string only when the mask changed it. The pass stops at eight nested strings.
- The pass runs only on a text with a quote mark that has 3, 7, 11 or more backslashes before it, which is depth 2 and deeper, or with the escape `\u0022` (#11796). A log whose documents are at depth 0 and 1 pays one search and no JSON parse.
- The pass masks the deepest document first, and a value with no quote marks ends before a run of backslashes of any length and a quote mark (#11791).
- The requirement "The value of a key in quote marks is masked and JSON stays valid" of `secret-masking` loses the sentence that states the limit, and the capability gains the requirement "A JSON document inside two or more strings is masked" with its scenarios.

## Capabilities

### New Capabilities

None. The change extends the capability `secret-masking`.

### Modified Capabilities

- `secret-masking`: the requirement "The value of a key in quote marks is masked and JSON stays valid" drops the two-string limit, and one requirement is added for the masking of a JSON document inside two or more strings.

## Impact

- Code: `src/devops_cli/security/sanitizer.py` (`redact_text` and seven new private helpers).
- Tests: `tests/security/test_secret_redaction.py`. The existing cases of that module and the Hypothesis properties of `tests/security/test_redaction_properties.py` already build documents at depths 2 and 3.
- No option, setting, message, manifest, label or dependency change. The change fits one pull request.

## Feasibility

**Premise verdict:** holds

- A run of the reproduction script of the issue on this tree (`main` at `d89fb67b2`) printed `masked` at depths 0 and 1 and `readable` at depths 2, 3 and 4, for each of `password`, `token`, `api_key` and `client_secret`. The script calls `redact_text` on `json.dumps({name: value, "user": "alice"})`, wrapped in `json.dumps({"body": text})` up to four times.
- The count of backslashes in a row before a quote mark in those documents is 0 at depth 0, 1 at depth 1, 3 at depth 2, 7 at depth 3 and 15 at depth 4, from `re.finditer(r'(\\+)"', text)` over each document. So three backslashes in a row happens at depth 2 and deeper only.
- A log of 10 000 lines, half at depth 0 and half at depth 1, of a `password` document and its `body` wrapper (579 999 characters), took a median of 0.509 s and, in a second run of the same command, 0.535 s to mask on this tree, each a median of 5 masks timed with `time.perf_counter`. That is the text and the command that the 5 % budget of the issue is measured with.
- The capability `secret-masking` holds 38 requirements (`grep -c '^### Requirement:' openspec/specs/secret-masking/spec.md`), well below the limit of 80. No active change modifies this capability.

## Existing Tool Considered

The alternatives check of 2026-12-26 in the issue body searched for a maintained library that masks a quoted value under a credential key inside a JSON string nested in another JSON string and keeps the JSON valid. It records verdict none, Tool: none found, and its searches found no such library. The change extends the masker of this project, `redact_text` in `src/devops_cli/security/sanitizer.py`, and reuses it at each decoded layer. It builds no new component and deletes no code.

The written cost, as the issue records it, is about 15 000 to 25 000 tokens and 30 to 60 minutes to build. The cost to keep and fix it is the change plus its tests, about 60 lines in `src/devops_cli/security/sanitizer.py` and their cases in `tests/security/test_secret_redaction.py`, a module that the repository already runs.
