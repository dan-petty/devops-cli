# Tasks

## 1. The eight parts (behavior)

Kind: behavior. Reads: `src/devops_cli/design/css/phosphor.css`, `docs/DESIGN.md` ("Phosphor layer"), the site rules of retric-ai/retric.ai.
Changes: `src/devops_cli/design/css/phosphor.css`, `tests/design/test_phosphor.py`.

- [x] 1.1 Add the failing tests: the declarations of each part, the parts of the stylesheet against the table "Components", and the sizes in Google Chrome.
  - Verification: `$ make test-browser`
- [x] 1.2 Add the rules of the eight parts.
  - Verification: `$ uv run pytest tests/design/test_phosphor.py`

## 2. Documents

Kind: documents. Changes: `docs/DESIGN.md`.

- [x] 2.1 Name each part and each variant in the table "Components" and in the paragraph of the hero frame. State the sizes in the rules "Display heading" and "Sizes".
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- retric-ai/retric.ai runs `devops design export --out assets/design` again, uses the classes of the layer in its markup and deletes its block "Parts of the concept that the design base does not have". This is a later pull request of that repository.
- Pending a person: the merge of the pull request, because only a person merges a pull request outside homelab.
