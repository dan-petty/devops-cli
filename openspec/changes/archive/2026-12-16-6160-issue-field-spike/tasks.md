# Tasks

## 1. Run the spike

> Kind: verification

- [x] 1.1 Make one test field and one test issue, write and read the value with the owner token and the App token, record the webhook deliveries, then delete the field and close the issue
  - Verification: `$ uv run devops gh api graphql -f query='query { repository(owner:"dan-petty", name:"devops-cli") { issueFields(first:5) { totalCount } } }'`

## 2. Documents

> Kind: documents

- [x] 2.1 Write the record in `docs/ROADMAP_WORKFLOW.md` and the dated line in ADR 0042
  - Verification: `$ uv run pytest -q tests/invariants/test_adr_records.py`
