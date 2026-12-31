# Tasks

## 1. The picture pair

- [x] 1.1 Write the tests of the block, of each refused form and of the image of a link preview, and see them fail
  - Verification: `$ uv run pytest tests/docs/test_vue_site_picture.py`
- [x] 1.2 Read the block in `vue_pages.py`, copy its files and show the picture of the theme with `docs-site.css`
  - Verification: `$ uv run pytest tests/docs/test_vue_site_picture.py`
- [x] 1.3 Draw `docs/assets/parts.mmd` and put the block into `README.md` and `ARCHITECTURE.md`
  - Verification: `$ uv run devops docs site build --renderer vue --strict`

## 2. The small faults of each site

- [x] 2.1 Write `404.html` and the link to report a mistake
  - Verification: `$ uv run pytest tests/docs/test_vue_site_not_found.py`
- [x] 2.2 Leave the instructions for agents out of the two renderers
  - Verification: `$ uv run pytest tests/docs/test_site_unpublished.py tests/docs/test_site.py tests/docs/test_vue_pages.py`
- [x] 2.3 Give a diagram the name of its heading and a band the height of one line, and build the bundle
  - Verification: `$ make web-ui-check`
- [x] 2.4 Add the browser tests of the theme, the 404 page, the bands and the names of the diagrams
  - Verification: `$ make test-browser`

## 3. Documents

- [x] 3.1 Correct `docs/DESIGN.md`, `docs/SDLC.md` and the help of `--strict`
  - Verification: `$ uv run devops docs check`

## Workflow follow-up

- Pending a person: upload `docs/assets/parts-light.png` as the social preview of the repository.
- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
