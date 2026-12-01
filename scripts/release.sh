#!/usr/bin/env bash
# Prepare a release locally: set the version, build the changelog, commit and tag,
# then move main on to the next development version. Pushing is left to you.
#   scripts/release.sh 0.1.0
set -euo pipefail
cd "$(dirname "$0")/.."

version=${1:?usage: scripts/release.sh <version>, e.g. 0.1.0}
[[ $version =~ ^([0-9]+)\.([0-9]+)\.([0-9]+)$ ]] || { echo "version must be X.Y.Z" >&2; exit 1; }
next="${BASH_REMATCH[1]}.$((BASH_REMATCH[2] + 1)).0.dev"

[[ $(git branch --show-current) == main ]] || { echo "release from main" >&2; exit 1; }
[[ -z $(git status --porcelain) ]] || { echo "working tree is not clean" >&2; exit 1; }
! git rev-parse -q --verify "refs/tags/$version" >/dev/null || { echo "tag $version exists" >&2; exit 1; }
compgen -G "CHANGES/*.*" >/dev/null || { echo "no changelog snippets in CHANGES/" >&2; exit 1; }

set_version() {
  sed -i -E "s/^version = \".*\"/version = \"$1\"/" pyproject.toml
  sed -i -E "s/^    version = \".*\"/    version = \"$1\"/" pulp_blocklist/app/__init__.py
}

set_version "$version"
towncrier build --yes --version "$version"
git add -A
git commit -q -m "chore(release): $version"
git tag -a "$version" -m "$version"

set_version "$next"
git commit -q -am "chore: bump version to $next"

cat <<MSG
Prepared release $version (tagged) and bumped main to $next.
Check with:  git log --oneline -3 && git show $version --stat
Publish:     git push origin main $version
MSG
