## REMOVED Requirements

### Requirement: Group-analysis arm protocol in the loop document
**Reason**: Phrase-reader tests against hand-written documentation are retired per #7243 and replaced by the recorded four-arm measurement in #5820.
**Migration**: Verify command examples in `docs/SELF_IMPROVEMENT.md` through the `resolve_devops_argv` parser test (`Check that parses the protocol commands`) and score arms with `devops_cli.ai.review.prompt_benchmark`.
