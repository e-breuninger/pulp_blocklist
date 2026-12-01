#!/usr/bin/env bash
# End-to-end check of pulp_blocklist against a real all-in-one Pulp with upstream
# pull-through remotes. Needs docker compose and internet access.
#   BASE_IMAGE=... tests/e2e/run.sh      # optional base image override
set -euo pipefail
cd "$(dirname "$0")"

PULP=${PULP:-http://localhost:8080}
compose() { docker compose -f compose.yml "$@"; }
api() {
  local method=$1 path=$2; shift 2
  curl -sSf -u admin:admin -X "$method" -H 'Content-Type: application/json' "$PULP$path" "$@"
}
json() { python3 -c "import json,sys; print(json.load(sys.stdin)$1)"; }
wait_task() {
  local task=$1 state
  for _ in $(seq 60); do
    state=$(api GET "$task" | json "['state']")
    [[ $state == completed ]] && return
    [[ $state == failed || $state == canceled ]] && { api GET "$task"; exit 1; }
    sleep 1
  done
  echo "task $task timed out" >&2; exit 1
}
# create <remote type> <distribution type> <name> <url>
create() {
  local remote
  remote=$(api POST "/pulp/api/v3/remotes/$1/" -d "{\"name\":\"$3\",\"url\":\"$4\"}" | json "['pulp_href']")
  wait_task "$(api POST "/pulp/api/v3/distributions/$2/" -d "{\"name\":\"$3\",\"base_path\":\"$3\",\"remote\":\"$remote\"}" | json "['task']")"
}
set_blocklist() { compose exec -T pulp bash -c 'cat > /etc/pulp/blocklist/blocklist.txt' < "$1"; sleep 3; }

failures=0
# expect <blocked|allowed> <description> <curl args...>
expect() {
  local want=$1 what=$2 code; shift 2
  code=$(curl -s -o /dev/null -w '%{http_code}' "$@")
  if [[ $want == blocked && $code == 403 ]] || [[ $want == allowed && $code =~ ^(200|302)$ ]]; then
    echo "ok   $want $what ($code)"
  else
    echo "FAIL $want $what ($code)"; failures=$((failures + 1))
  fi
}

compose up -d --build --wait
compose exec -T pulp pulpcore-manager reset-admin-password --password admin >/dev/null

create python/python python/pypi pypi https://pypi.org/
create npm/npm npm/npm npm https://registry.npmjs.org
create maven/maven maven/maven maven https://repo.maven.apache.org/maven2/
create container/pull-through container/pull-through docker https://registry-1.docker.io

set_blocklist blocklist.txt

six_url() { curl -sf "$PULP/pypi/pypi/simple/six/" | grep -o "href=\"[^\"]*six-$1-py2.py3-none-any.whl[^\"]*\"" | head -1 | sed 's/^href="//; s/"$//; s/&amp;/\&/g'; }
manifest=(-u admin:admin -H 'Accept: application/vnd.oci.image.index.v1+json, application/vnd.docker.distribution.manifest.list.v2+json')

check_all() {
  expect blocked "pypi six 1.16.0" "$(six_url 1.16.0)"
  expect allowed "pypi six 1.17.0" "$(six_url 1.17.0)"
  expect blocked "npm left-pad 1.2.0" "$PULP/pulp/content/npm/left-pad/-/left-pad-1.2.0.tgz"
  expect allowed "npm left-pad 1.3.0" "$PULP/pulp/content/npm/left-pad/-/left-pad-1.3.0.tgz"
  expect blocked "maven junit 4.12" "$PULP/pulp/content/maven/junit/junit/4.12/junit-4.12.pom"
  expect allowed "maven junit 4.13.2" "$PULP/pulp/content/maven/junit/junit/4.13.2/junit-4.13.2.pom"
  expect blocked "container alpine:3.18" "${manifest[@]}" "$PULP/v2/docker/library/alpine/manifests/3.18"
  expect allowed "container alpine:3.20" "${manifest[@]}" "$PULP/v2/docker/library/alpine/manifests/3.20"
}
check_all

# Hot reload: an emptied list unblocks without restarting anything
set_blocklist /dev/null
expect allowed "npm left-pad 1.2.0 after unblocking" "$PULP/pulp/content/npm/left-pad/-/left-pad-1.2.0.tgz"

if [[ ${KEEP:-} != 1 ]]; then compose down -v; fi
[[ $failures == 0 ]] || { echo "$failures checks failed"; exit 1; }
echo "all checks passed"
