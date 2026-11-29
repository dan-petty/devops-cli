# Tasks

## 1. Behavior

- [x] 1.1 Add failing tests verifying `factory.build_agent`, `implement_step.build_agent`, `devops ai chat`, and `investigate` include the `style_ste100.md` request in agent instructions
  - Verification: `$ uv run pytest tests/ai/client/test_agent_factory.py tests/roadmap/implement/test_roadmap_implement_step.py tests/commands/test_ai_cmd.py tests/roadmap/refine/test_roadmap_refine_investigation.py -k style_request`
- [x] 1.2 Add `with_style_request` handling to `factory.build_agent` and `implement_step.build_agent`
  - Verification: `$ uv run pytest tests/ai/client/test_agent_factory.py tests/roadmap/implement/test_roadmap_implement_step.py tests/commands/test_ai_cmd.py tests/roadmap/refine/test_roadmap_refine_investigation.py`

## 2. Verification

- [x] 2.1 Archive OpenSpec and verify `fail-to-pass` plus CI quality gates
  - Verification: `$ uv run devops ci fail-to-pass --base origin/main && uv run devops ci --check --no-cache --only lint,format,typecheck,docs,openspec,test-tree`
