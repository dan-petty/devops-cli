# roadmap-refine/proposal Specification Delta

## ADDED Requirements

### Requirement: A split requires at least two parts
`RefinementProposal` SHALL refuse `fits_one_pr` `false` when `split_offs` holds fewer than 2 parts, and the `Fit` section MUST render the true count of `split_offs` without any fallback.

#### Scenario: Reply with an empty or single-part split
- **WHEN** a refine reply has `fits_one_pr` `false` and fewer than 2 items in `split_offs`
- **THEN** schema validation refuses it so `chat_structured` retries and no record holds `refine.next_step` `split` with fewer than 2 parts
