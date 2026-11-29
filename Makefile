# Build targets that call an open tool through its own command line. Each target names the files
# it writes; commit them, and never edit them by hand.

# Style Dictionary at the version that package-lock.json pins: `npm ci --ignore-scripts` at the root
# installs it into node_modules/.bin (#6409). docs/DESIGN.md gives the steps.
STYLE_DICTIONARY ?= node_modules/.bin/style-dictionary

# The token build: design/tokens/*.tokens.json to docs/assets/css/tokens-*.css,
# src/devops_cli/design/tokens-*.{css,json}, and src/devops_cli/design/hosted/*.css
# (docs/DESIGN.md, "Token pipeline").
.PHONY: design-tokens
design-tokens:
	$(STYLE_DICTIONARY) build -c design/sd/base.json
	$(STYLE_DICTIONARY) build -c design/sd/light.json
	$(STYLE_DICTIONARY) build -c design/sd/dark.json
	$(STYLE_DICTIONARY) build -c design/sd/dark-explicit.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/argocd-light.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/argocd-dark.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/gitea-light.json
	$(STYLE_DICTIONARY) build -c design/sd/hosted/gitea-dark.json
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-argocd-light.css src/devops_cli/design/css/hosted/argocd.css > src/devops_cli/design/hosted/argocd-light.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-argocd-dark-explicit.css src/devops_cli/design/css/hosted/argocd.css > src/devops_cli/design/hosted/argocd-dark.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-argocd-light.css src/devops_cli/design/hosted/tokens-argocd-dark.css src/devops_cli/design/css/hosted/argocd.css > src/devops_cli/design/hosted/argocd.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-gitea-light.css src/devops_cli/design/css/hosted/gitea.css > src/devops_cli/design/hosted/gitea-light.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-gitea-dark-explicit.css src/devops_cli/design/css/hosted/gitea.css src/devops_cli/design/css/hosted/gitea-dark.css > src/devops_cli/design/hosted/gitea-dark.css
	cat src/devops_cli/design/tokens-base.css src/devops_cli/design/hosted/tokens-gitea-light.css src/devops_cli/design/hosted/tokens-gitea-dark.css src/devops_cli/design/css/hosted/gitea.css src/devops_cli/design/css/hosted/gitea-auto.css > src/devops_cli/design/hosted/gitea.css
