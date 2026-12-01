"""Content app hook: refuse blocked package files before pulpcore serves them.

pulpcore imports ``<plugin>.app.content`` while building the aiohttp application,
before it is frozen, so a middleware can still be appended. It wraps every
content request, including ones answered from the response cache or redirected
to object storage.
"""

from aiohttp import web
from asgiref.sync import sync_to_async
from django.conf import settings

from pulpcore.plugin.content import app

from pulp_blocklist.paths import parse

from .blocklist import (
    ECOSYSTEM_BY_PLUGIN,
    blocked_message,
    get_blocklist,
    log_blocked,
    resolve_distribution,
)


def _check(path):
    """Return the 403 message for ``path`` below the content prefix, or None."""
    blocklist = get_blocklist()
    if not blocklist:
        return None
    resolved = resolve_distribution(path)
    if resolved is None:
        return None
    _, pulp_type, rest = resolved
    ecosystem = ECOSYSTEM_BY_PLUGIN.get(pulp_type.split(".", 1)[0])
    if not ecosystem or not blocklist.has(ecosystem):
        return None
    parsed = parse(ecosystem, rest)
    if parsed is None:
        return None
    name, version = parsed
    rule = blocklist.match(ecosystem, name, version)
    if rule is None:
        return None
    log_blocked(ecosystem, name, version, rule, path)
    return blocked_message(ecosystem, name, version, rule)


@web.middleware
async def blocklist_middleware(request, handler):
    prefix = settings.CONTENT_PATH_PREFIX
    if request.method in ("GET", "HEAD") and request.path.startswith(prefix):
        message = await sync_to_async(_check)(request.path[len(prefix) :])
        if message:
            raise web.HTTPForbidden(text=message, headers={"X-Pulp-Blocklist": "blocked"})
    return await handler(request)


app.middlewares.append(blocklist_middleware)
