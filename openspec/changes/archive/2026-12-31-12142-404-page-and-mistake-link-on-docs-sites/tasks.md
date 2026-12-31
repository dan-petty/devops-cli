# Tasks

## 1. The faults of each site

- [x] 1.1 Write `404.html` and the link to report a mistake
  - Verification: `$ uv run pytest tests/docs/test_vue_site_not_found.py`
- [x] 1.2 Leave the instructions for agents out of the two renderers
  - Verification: `$ uv run pytest tests/docs/test_site_unpublished.py tests/docs/test_site.py tests/docs/test_vue_pages.py`
- [x] 1.3 Give a diagram the name of its heading and a band the height of one line, and build the bundle
  - Verification: `$ make web-ui-check`
- [x] 1.4 Add the browser tests of the 404 page, the bands and the names of the diagrams
  - Verification: `$ make test-browser`

## 2. Documents

- [x] 2.1 Correct `docs/DESIGN.md`, `docs/SDLC.md` and the paths of the Pages workflow
  - Verification: `$ uv run devops docs check`
