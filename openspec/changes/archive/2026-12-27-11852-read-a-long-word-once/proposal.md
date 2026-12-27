# Proposal

## Why

`mask_private_hosts` needs a time that grows with the square of one long word of letters, digits, dots and hyphens (#11852). A text of 16 KB takes 7.45 s. The privacy gate of the brain, the incident text and the transcript audit call it on text that they did not write.

## What Changes

- The expression for host names in `PRIVATE_HOST_PATTERNS` starts at the first character of a word only.
- The mask starts at the first character of that word. A hyphen or a dot before the name is masked with it, and so is a part of a name after a letter outside ASCII, which stayed in the text before.
- A word with only dots and hyphens before the last part, such as `..local` in a relative import, names no host and stays.
- `PRIVATE_HOST_PATTERNS` stays the one source for the scrubber of Logfire.
- Fits one pull request.

## Capabilities

**New Capabilities**: none.

**Modified Capabilities**:
- `secret-masking`: one ADDED requirement for the time and the start of the mask.

## Impact

- Code: one expression in `src/devops_cli/security/sanitizer.py`.
- Tests: `tests/security/test_private_host_masking.py`.
- No new library, option, setting, message, manifest or dependency.

## Feasibility

**Premise verdict:** holds

On 10dab0970, `mask_private_hosts` of a word of 400 KB does not end in 30 s for `a.`, `a-` and `00-`. With the change, 800 KB take 0.19 s.

## Existing Tool Considered

The engine `re` of the standard library stays. `google-re2` reads each expression in linear time, but it has no lookbehind and would be a new binary dependency for one expression.
