## 1. Tests First

- [x] 1.1 Add failing unit tests for `backend_label` in `tests/telemetry/test_telemetry_instruments.py`
- [x] 1.2 Add failing unit tests for `track_request_spend` and `SpendLedger.record_request` in `tests/ai/spend/test_ai_spend_ledger.py`

## 2. Implementation

- [x] 2.1 Add `backend_label` in `src/devops_cli/telemetry/instruments.py` and export it
- [x] 2.2 Add `backend` field to `SpendRecord` and column/migration to `SpendLedger`
- [x] 2.3 Wire `backend_label(served_by, served_model)` in `track_request_spend` and `SpendLedger.record_request`

## 3. Verification

- [x] 3.1 Pass pytest on spend and telemetry test suites
- [x] 3.2 Pass `devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree` and `fail-to-pass --base origin/main`
