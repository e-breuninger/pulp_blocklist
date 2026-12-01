"""API hook: refuse blocked container manifests on the registry API.

Container manifests are served by pulp-api under ``/v2/<repository>/manifests/<ref>``,
blobs alone are useless without one, so blocking the manifest blocks the image.
"""

import re

from django.http import JsonResponse

from pulp_blocklist.paths import container_names

from .blocklist import base_paths, blocked_message, get_blocklist, log_blocked


def _pull_through_prefixes(repository):
    """Registry paths of the pull-through distribution serving ``repository``.

    pulp_container may keep the path in a label with a generated base_path, so its
    own lookup is used where available.
    """
    try:
        from pulp_container.app.pull_through import (
            get_pull_through_distribution,
            get_pull_through_distribution_path,
        )

        from pulpcore.plugin.util import get_domain
    except ImportError:
        return base_paths("container")
    distribution = get_pull_through_distribution(repository, get_domain())
    return [get_pull_through_distribution_path(distribution)] if distribution else []


_MANIFEST = re.compile(r"^/v2/(?P<repository>.+)/manifests/(?P<reference>[^/]+)$")


class BlocklistMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        if request.method in ("GET", "HEAD") and (match := _MANIFEST.match(request.path)):
            blocklist = get_blocklist()
            if blocklist.has("container"):
                repository, reference = match.group("repository", "reference")
                names = container_names(repository, _pull_through_prefixes(repository))
                rule = blocklist.match("container", names, reference)
                if rule is not None:
                    log_blocked("container", repository, reference, rule, request.path)
                    message = blocked_message("container", repository, reference, rule)
                    # OCI distribution spec error body, shown by docker/podman as "denied: ..."
                    return JsonResponse(
                        {"errors": [{"code": "DENIED", "message": message, "detail": {}}]},
                        status=403,
                        headers={"X-Pulp-Blocklist": "blocked"},
                    )
        return self.get_response(request)
