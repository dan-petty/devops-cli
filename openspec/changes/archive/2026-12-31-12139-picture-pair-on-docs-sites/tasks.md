# Tasks

## 1. The picture pair

- [x] 1.1 Write the tests of the block, of each refused form and of the image of a link preview, and see them fail
  - Verification: `$ uv run pytest tests/docs/test_vue_site_picture.py`
- [x] 1.2 Read the block in `vue_pages.py`, copy its files and show the picture of the theme with `docs-site.css`
  - Verification: `$ uv run pytest tests/docs/test_vue_site_picture.py`
- [x] 1.3 Draw `docs/assets/parts.mmd` and put the block into `README.md` and `ARCHITECTURE.md`
  - Verification: `$ uv run devops docs site build --renderer vue --strict`
- [x] 1.4 Add the browser test of the picture of each theme
  - Verification: `$ make test-browser`

## 2. Documents

- [x] 2.1 Correct `docs/DESIGN.md`, `docs/SDLC.md` and the help of `--strict`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: upload `docs/assets/parts-light.png` as the social preview of the repository.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
