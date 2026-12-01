# Contributing

Issues and pull requests are welcome on
[GitHub](https://github.com/e-breuninger/pulp_blocklist). For security issues, please
use [private vulnerability reporting](https://github.com/e-breuninger/pulp_blocklist/security/advisories/new)
instead of a public issue.

## Development

```bash
python -m venv .venv && . .venv/bin/activate
pip install -r lint_requirements.txt -r unittest_requirements.txt
make lint test
make e2e   # real Pulp with upstream pull-through remotes, needs docker compose and internet
```

The matching logic (`pulp_blocklist/rules.py`, `pulp_blocklist/paths.py`) has no Pulp
dependency and is covered by the unit tests. `pulp_blocklist/app/` holds the parts that
hook into Pulp; changes there should be verified with `make e2e`.

## Changelog

Every user visible change needs a [towncrier](https://towncrier.readthedocs.io/) snippet
in `CHANGES/`, named `<issue>.<type>` or `+<name>.<type>` without an issue. Types are
`feature`, `bugfix`, `doc`, `removal`, `deprecation` and `misc`:

```bash
echo "Support Ruby gems." > CHANGES/42.feature
```

## Releasing

1. Set the release version in `pyproject.toml` and `pulp_blocklist/app/__init__.py`
   (e.g. `0.1.0.dev` → `0.1.0`), run `towncrier build --version 0.1.0` and commit.
2. Tag the commit with the version (`git tag 0.1.0`) and push the tag. The release
   workflow builds the package, publishes it to PyPI and creates the GitHub release.
3. Bump both files to the next development version (e.g. `0.2.0.dev`) and commit.
