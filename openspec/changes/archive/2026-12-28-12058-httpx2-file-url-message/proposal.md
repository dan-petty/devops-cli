# Proposal: #12058

## Why
`test_create_pydantic_ai_provider_never_reads_a_file_base_url` compares the exact message text of `httpx2`. Release 2.18.4 changed that text, so the update of the library (#12045) cannot merge. The text is not a contract of the library.

## What Changes
- The test compares the type of the cause, `httpx2.UnsupportedProtocol`, and not its text.
- The product code does not change. A provider refuses a `file://` base URL with both releases before any connect.

The change fits one pull request.

## Capabilities
None. No behavior of the product changes, so the change sets `skip_specs: true`.

## Impact
`tests/ai/agents/test_security_sandbox_and_protection.py`.

## Feasibility
- The test on `main` at `189ccb8a4` passes with `httpx2` 2.18.3 and fails with 2.18.4. The library gives `Request URL has an unsupported protocol 'file://'.` in place of `Request URL is missing an 'http://' or 'https://' protocol.`
- The changed test passes with both releases.
- With 2.18.4 and a provider client that has a transport for `file://`, the changed test fails: `DID NOT RAISE APIConnectionError`.

## Existing Tool Considered
The exception type of `httpx2` is sufficient. No new tool is necessary.
