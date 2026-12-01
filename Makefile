.PHONY: format
format:
	ruff format
	ruff check --select I --fix

.PHONY: lint
lint:
	yamllint -s -d '{extends: relaxed, rules: {line-length: disable}}' .github
	ruff format --check --diff
	ruff check --output-format concise
	check-manifest
	@# Plugins must only use the public pulpcore API
	@! grep -rnE "from pulpcore\.app|import pulpcore\.app" pulp_blocklist --include=*.py

.PHONY: test
test:
	pytest pulp_blocklist/tests/unit

.PHONY: e2e
e2e:
	tests/e2e/run.sh
