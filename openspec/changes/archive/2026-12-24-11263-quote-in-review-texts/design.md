# Design: #11263

## Decisions

- **Put the rule before the last line of each prompt.** The first replay had the rule after the style request, at the end of the system prompt. A second replay used the complete prompt as it ships, where the style request follows the rule, and 0 of 13 replies had a text that ends at a quote.
- **Ask for a single quote, not for an escaped double quote.** The model writes the reply under a JSON schema and does not escape the quote reliably. A single quote needs no escape.

## Rejected alternatives

- **Fail the review when a text ends at a quote.** Rejected: a new attempt costs a full review call, and the same request ended at a quote in 3 of 6 replies.
- **Change the reply from JSON to text.** Rejected: the step reads the verdict and the places from the schema.
- **Add the rule to each prompt of the roadmap jobs.** Rejected: 0 of 22 sections of the refine proposals of the same day ended at a quote.
