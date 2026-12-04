# Design

## Decisions

- One new credential for the activity read. The gateway key and the management key have different rights and different owners of the risk: the management key reads the account activity and can manage keys, so it never feeds the gateway Secret.
- The Secret row has no `adopt_from` and no generator: only a person at the OpenRouter dashboard makes a management key (SECURITY.md, Agent Steps, credential rotation). The row stays `required=False` and in `OPTIONAL_FEATURE_SECRETS`, so the push skips it with a warning until the key exists.

## Rejected alternatives

- Keep the gateway key and ask OpenRouter for a rule on it: OpenRouter documents the activity endpoint as management-key only.
- Read the spend from the LiteLLM database instead of OpenRouter: that is the gateway side of the comparison, so it cannot reconcile against the provider.
