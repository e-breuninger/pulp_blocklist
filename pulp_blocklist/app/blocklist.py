"""Glue between the blocklist file, the Pulp database and the pure matching code.

The rules come from ``BLOCKLIST_FILE``, typically a mounted ConfigMap. Every
``BLOCKLIST_CACHE_TTL`` seconds each process stats the file and re-reads it when it
changed, so edits apply without restarting any Pulp component. The distribution
index (base_path -> type) is cached for the same time to spare a database query
per request.
"""

import logging
import os
import time

from django.conf import settings

from pulp_blocklist.rules import Blocklist, parse_text

log = logging.getLogger("pulp_blocklist")

# Distribution pulp_type prefix (plugin label) -> blocklist ecosystem
ECOSYSTEM_BY_PLUGIN = {
    "python": "python",
    "npm": "npm",
    "maven": "maven",
    "container": "container",
}


class _FileRules:
    def __init__(self):
        self._checked = None
        self._signature = None
        self._blocklist = Blocklist([])

    def get(self):
        now = time.monotonic()
        if self._checked is None or now - self._checked > settings.BLOCKLIST_CACHE_TTL:
            self._checked = now
            self._reload()
        return self._blocklist

    def _reload(self):
        path = settings.BLOCKLIST_FILE
        try:
            stat = os.stat(path)
        except FileNotFoundError:
            if self._signature != "missing":
                log.info("No blocklist file at %s, nothing is blocked", path)
                self._signature = "missing"
                self._blocklist = Blocklist([])
            return
        except OSError:
            log.exception("Cannot stat blocklist %s, keeping the previous rules", path)
            return
        signature = (stat.st_ino, stat.st_mtime_ns, stat.st_size)
        if signature == self._signature:
            return
        try:
            with open(path, encoding="utf-8") as fp:
                blocklist, errors = parse_text(fp.read())
        except (OSError, UnicodeDecodeError):
            log.exception("Cannot read blocklist %s, keeping the previous rules", path)
            return
        for number, message in errors:
            log.error("Ignoring invalid blocklist line %s:%s: %s", path, number, message)
        self._signature = signature
        self._blocklist = blocklist
        count = sum(len(rules) for rules in blocklist.rules.values())
        log.info("Loaded %d blocklist rules from %s", count, path)

    def clear(self):
        self._checked = None
        self._signature = None


class _Distributions:
    def __init__(self):
        self._loaded = None
        self._types = {}

    def get(self):
        now = time.monotonic()
        if self._loaded is None or now - self._loaded > settings.BLOCKLIST_CACHE_TTL:
            from pulpcore.plugin.models import Distribution

            self._types = dict(Distribution.objects.values_list("base_path", "pulp_type"))
            self._loaded = now
        return self._types

    def clear(self):
        self._loaded = None


_rules = _FileRules()
_distributions = _Distributions()


def get_blocklist():
    return _rules.get()


def clear_cache():
    _rules.clear()
    _distributions.clear()


def resolve_distribution(path):
    """Split ``path`` into the longest matching base path, its pulp_type and the rest."""
    types = _distributions.get()
    path = path.strip("/")
    candidate = path
    while candidate:
        if candidate in types:
            return candidate, types[candidate], path[len(candidate) :].lstrip("/")
        candidate = candidate.rpartition("/")[0]
    return None


def base_paths(plugin):
    return [bp for bp, t in _distributions.get().items() if t.split(".", 1)[0] == plugin]


def blocked_message(ecosystem, name, version, rule):
    message = f"{ecosystem} package {name} {version} is blocked by the Pulp blocklist"
    if rule.reason:
        message += f": {rule.reason}"
    return message


def log_blocked(ecosystem, name, version, rule, path):
    log.warning(
        "Blocked %s package %s %s by rule %r: %s", ecosystem, name, version, rule.name, path
    )
