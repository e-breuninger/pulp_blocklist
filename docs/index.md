# pulp_blocklist

`pulp_blocklist` refuses downloads of packages you list in a plain text file, across
every Python, npm, Maven and container distribution of a Pulp instance. Use it to stop
known-bad releases (compromised packages, critical CVEs) from being pulled through
your Pulp cache while upstream still serves them.

There is no API and no database table: the list is a file, typically a Kubernetes
ConfigMap mounted into the Pulp pods. Pulp re-reads it when it changes, so updates
apply without restarting anything.

```mermaid
flowchart LR
    F["blocklist.txt<br/>(ConfigMap)"] -. re-read on change .-> C & A
    pip & npm & mvn -- "/pulp/content/..." --> C["pulpcore-content<br/>middleware"]
    docker -- "/v2/.../manifests/..." --> A["pulpcore-api<br/>middleware"]
    C -- blocked --> X["403 + reason"]
    A -- blocked --> X
    C -- allowed --> S["normal Pulp serving"]
    A -- allowed --> S
```

## The blocklist file

One rule per line:

```text
<ecosystem>  <name>  [<versions>]  [# reason]
```

```text
# ecosystem  name                                  versions                   # reason
pypi         requests                              <2.32.0                    # CVE-2024-35195
npm          event-stream                          3.3.6                      # malicious flatmap-stream
npm          ua-parser-js                          0.7.29 || 0.8.0 || 1.0.0   # hijacked releases
maven        org.apache.logging.log4j:log4j-core   [2.0-beta9,2.15.0)         # CVE-2021-44228
container    library/nginx                         1.19.* 1.20.0
npm          some-hijacked-package                                            # every version
```

A longer example with real incidents is in [example-blocklist.txt](example-blocklist.txt).

| Column | Meaning |
|---|---|
| `ecosystem` | `python` (alias `pypi`), `npm`, `maven` or `container` (aliases `docker`, `oci`) |
| `name` | Package name, or an [fnmatch](https://docs.python.org/3/library/fnmatch.html) glob such as `org.apache.logging.log4j:*`. Python names are compared [normalized](https://packaging.python.org/en/latest/specifications/name-normalization/); npm and container names case-insensitively; Maven uses `groupId:artifactId`. Containers use the upstream repository, e.g. `library/nginx` for Docker Hub's `nginx`. |
| `versions` | Optional, everything between the name and `#`. Omitted or `*` blocks every version. Written in the ecosystem's own syntax, see below. |
| `reason` | Everything after `#`, returned to the client in the 403 response and logged. |

### Versions

Each ecosystem uses its own range syntax and version ordering, so ranges can be copied
from advisories as they are:

| Ecosystem | Syntax | Examples | Evaluated by |
|---|---|---|---|
| python | [PEP 440 specifiers](https://packaging.python.org/en/latest/specifications/version-specifiers/), as in pip. A bare version means `==`. | `==1.16.0`, `<2.32.0`, `>=2.0,<2.32.0`, `==1.19.*` | [packaging](https://packaging.pypa.io/) |
| npm | [node-semver ranges](https://github.com/npm/node-semver#ranges), as in `package.json` | `3.3.6`, `<1.3.0`, `^1.2.0`, `>=1.0.0 <2.0.0`, `1.0.0 \|\| 2.0.0` | [univers](https://github.com/aboutcode-org/univers) |
| maven | [Maven version ranges](https://maven.apache.org/enforcer/enforcer-rules/versionRanges.html). A bare version means exactly that version. | `2.14.1`, `[2.0-beta9,2.15.0)`, `(,1.0],[1.2,)` | [univers](https://github.com/aboutcode-org/univers) |
| container | Tags or digests, globs allowed, alternatives separated by spaces. Image tags have no common ordering, so there are no ranges. | `1.19.0`, `1.19.* 1.20.0`, `sha256:…` | fnmatch |

Pre-releases are matched like any other version (`<2.32.0` blocks `2.31.0rc1`), and
Maven snapshots sort before their release (`[1.0,2.0)` blocks `2.0-SNAPSHOT`). A
range that is invalid or matches nothing is reported as an error instead of being
silently ignored.

Invalid lines are logged and skipped, the remaining rules stay enforced. If the file
cannot be read, the previously loaded rules stay in place. A missing file blocks
nothing.

Validate a file without Pulp, e.g. in CI:

```bash
pip install pulp-blocklist
python -m pulp_blocklist.check blocklist.txt
```

## What is blocked where

| Ecosystem | Request | Blocked by |
|---|---|---|
| Python | package files below `/pulp/content/<base_path>/` (wheels, sdists, their `.metadata`) | content app |
| npm | tarballs `/pulp/content/<base_path>/<name>/-/<name>-<version>.tgz` | content app |
| Maven | files in `/pulp/content/<base_path>/<group>/<artifact>/<version>/` (jar, pom, checksums) | content app |
| Container | manifests `/v2/<repository>/manifests/<tag or digest>` | API |

The check runs before Pulp's response cache and before redirects to object storage,
so already cached packages are blocked as well. Index and metadata responses (PyPI
simple pages, npm packuments, `maven-metadata.xml`, container tag lists) are not
filtered: clients still see blocked versions and fail with a clear 403 on download
instead of silently resolving to another version.

## Installation

```bash
pip install pulp-blocklist
```

and restart Pulp. The plugin has no migrations.

## Settings

| Setting | Default | Meaning |
|---|---|---|
| `BLOCKLIST_FILE` | `/etc/pulp/blocklist/blocklist.txt` | The blocklist file |
| `BLOCKLIST_CACHE_TTL` | `10` | Seconds between checks whether the file changed. Also how long the base path to distribution type index is reused. |

## Kubernetes

Create the ConfigMap from the file and update it the same way whenever the list
changes:

```bash
kubectl create configmap pulp-blocklist --from-file=blocklist.txt \
  --dry-run=client -o yaml | kubectl apply -f -
```

Mount it into the `pulpcore-api` and `pulpcore-content` pods **as a directory**.
Kubernetes only updates ConfigMap volumes in place when they are mounted without
`subPath`. `optional: true` lets Pulp start before the ConfigMap exists.

```yaml
spec:
  template:
    spec:
      containers:
        - name: api  # and the content container
          volumeMounts:
            - name: blocklist
              mountPath: /etc/pulp/blocklist
              readOnly: true
      volumes:
        - name: blocklist
          configMap:
            name: pulp-blocklist
            optional: true
```

The kubelet propagates ConfigMap changes within about a minute, then each Pulp
process picks them up within `BLOCKLIST_CACHE_TTL` seconds.

## Limitations

- Container rules match tags and digests as requested. A tag rule does not block
  pulling the same image by digest. List the digest as well to cover that.
- Container blobs are not checked, a manifest is needed to use them anyway.
- [Domains](https://pulpproject.org/pulpcore/docs/admin/guides/domains/) are not
  supported yet: the plugin refuses to load with `DOMAIN_ENABLED`.
- Only the Python, npm, Maven and container plugins are understood. Distributions
  of other plugins are never blocked.

## Development

```bash
pip install packaging univers pytest
pytest pulp_blocklist/tests/unit
tests/e2e/run.sh   # real Pulp with upstream pull-through remotes, needs docker compose
```
