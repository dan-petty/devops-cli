# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Change the expected size of the small row in the tests, and add the two policy checks of an update
  - Verification: `$ uv run devops ci test tests/roadmap/implement/test_roadmap_implement_size.py`
- [x] 1.2 Set the small row to 2 CPUs, and change the size rule of the admission policy
  - Verification: `$ uv run devops ci --check --only k8s`

## 2. Documents

Kind: other.

- [x] 2.1 Update `docs/CLUSTER.md`
  - Verification: `$ uv run devops ci docs`

## Workflow follow-up

- Pending a person: review the diff in tuicr (tuicr -r <base>..HEAD).
