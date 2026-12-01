"""pulp_blocklist settings, overridable in the Pulp settings like any other."""

# Blocklist file, one rule per line, see docs/index.md. Mount it as a directory
# (ConfigMap volume without subPath) so updates reach running pods.
BLOCKLIST_FILE = "/etc/pulp/blocklist/blocklist.txt"

# Seconds between checks whether the file changed, and how long the distribution
# index is reused.
BLOCKLIST_CACHE_TTL = 10

# Registry API hook for container manifests (/v2/<name>/manifests/<ref>)
MIDDLEWARE = ["dynaconf_merge", "pulp_blocklist.app.middleware.BlocklistMiddleware"]
