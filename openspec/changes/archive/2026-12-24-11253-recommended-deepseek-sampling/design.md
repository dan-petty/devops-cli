# Design: #11253

## Decisions

- **Set the sampling at `ai`, beside `ai.model`.** The reviewers and other tasks inherit the model, so a value at each task can miss one. The test reads the resolved task, so it also finds a task that inherits the model.
- **Use explicit values.** The replay tested them.
- **Keep the cap and the second attempt.** They are a guard for a reply that has no end for another reason.

## Rejected alternatives

- **Change `DEFAULT_AI_TEMPERATURE` and `DEFAULT_AI_TOP_P`.** Rejected: the defaults also serve the local models of a workstation, which have other recommended values.
- **Set `use_model_sampling: true`.** Rejected: the request then holds no sampling, and the provider selects it.
- **Set the effort to `low`.** Rejected: it also gave 0 cut replies, but on the same 20 calls its replies were not shorter or cheaper than with `medium`.

## Risks / Trade-offs

- [A higher temperature gives more different answers.] → The publisher measured the model at these values. In the replay, 8 of the 10 requests got an answer with both settings, and the most frequent verdict was the same for all 8.
