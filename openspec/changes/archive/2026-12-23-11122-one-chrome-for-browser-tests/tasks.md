# Tasks

## 1. Share the browser

- [x] 1.1 Add the session fixture `chrome` and use it in `chrome_page`
  - Verification: `$ make test-browser`
- [x] 1.2 Stop the file server of the documentation site tests without a wait
  - Verification: `$ make test-browser`
- [x] 1.3 Skip the compile step in the setup of the job `Browser`
  - Verification: `$ make lint`
