# Tasks

- [x] 1. Test that each of the two calls of `tofu show -json` has the option `-no-color`
  - Verification: `$ uv run pytest tests/tf/test_tf_analysis.py`
- [x] 2. Give the option to the two calls
  - Verification: `$ uv run pytest tests/tf/test_tf_analysis.py tests/tf/test_converge.py`
