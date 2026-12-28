# Tasks

## 1. Compare the type
Kind: other.

- [x] 1.1 Compare the type of the cause in `test_create_pydantic_ai_provider_never_reads_a_file_base_url` and drop its text.
  - Verification: `$ uv run --with httpx2==2.18.4 --with httpcore2==2.18.4 pytest -n 0 --no-cov tests/ai/agents/test_security_sandbox_and_protection.py`
