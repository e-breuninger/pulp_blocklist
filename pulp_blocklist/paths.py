"""Map a path below a distribution to the package name and version it serves.

Every parser returns ``(name, version)`` or ``None`` when the path is not a
versioned package file (index pages, metadata, directory listings), which is then
never blocked.
"""

from packaging.utils import (
    InvalidSdistFilename,
    InvalidWheelFilename,
    parse_sdist_filename,
    parse_wheel_filename,
)

_SDIST_SUFFIXES = (".tar.gz", ".zip", ".tar.bz2", ".tar.xz", ".tgz", ".tar")


def parse_python(path):
    """``requests-2.31.0-py3-none-any.whl`` (optionally with a ``.metadata`` suffix)."""
    filename = path.rsplit("/", 1)[-1]
    filename = filename.removesuffix(".metadata")
    try:
        if filename.endswith(".whl"):
            name, version, _, _ = parse_wheel_filename(filename)
            return str(name), str(version)
        if filename.endswith(_SDIST_SUFFIXES):
            name, version = parse_sdist_filename(filename)
            return str(name), str(version)
    except (InvalidWheelFilename, InvalidSdistFilename):
        pass
    # Legacy sdists and eggs: <name>-<version>.<ext> with a dashed name
    for suffix in (*_SDIST_SUFFIXES, ".egg"):
        if filename.endswith(suffix):
            stem = filename.removesuffix(suffix)
            if stem.endswith(".egg"):
                stem = stem.removesuffix(".egg")
            parts = stem.split("-")
            for i in range(1, len(parts)):
                if parts[i][:1].isdigit():
                    return "-".join(parts[:i]), parts[i]
    return None


def parse_npm(path):
    """``lodash/-/lodash-4.17.21.tgz`` or ``@types/node/-/node-20.1.0.tgz``."""
    package, sep, filename = path.partition("/-/")
    if not sep or not package or "/" in filename or not filename.endswith(".tgz"):
        return None
    basename = package.rsplit("/", 1)[-1]
    prefix = f"{basename}-"
    if not filename.startswith(prefix):
        return None
    version = filename[len(prefix) : -len(".tgz")]
    return (package, version) if version else None


def parse_maven(path):
    """``org/apache/logging/log4j/log4j-core/2.14.1/log4j-core-2.14.1.jar``.

    The name is ``groupId:artifactId``. Artifact level files like
    ``maven-metadata.xml`` carry no version and are not matched.
    """
    parts = path.strip("/").split("/")
    if len(parts) < 4:
        return None
    *group, artifact, version, filename = parts
    if not filename.startswith(f"{artifact}-"):
        return None
    return f"{'.'.join(group)}:{artifact}", version


PARSERS = {
    "python": parse_python,
    "npm": parse_npm,
    "maven": parse_maven,
}


def parse(ecosystem, path):
    parser = PARSERS.get(ecosystem)
    return parser(path) if parser else None


def container_names(repository, base_paths):
    """Names a container repository path is matched under.

    ``docker/library/nginx`` served by the pull-through distribution ``docker`` is
    matched as ``docker/library/nginx`` and as the upstream name ``library/nginx``.
    A single segment upstream name (``docker/nginx``) is also tried as Docker Hub's
    ``library/nginx``.
    """
    names = [repository]
    for base_path in base_paths:
        if repository.startswith(f"{base_path}/"):
            upstream = repository[len(base_path) + 1 :]
            names.append(upstream)
            if "/" not in upstream:
                names.append(f"library/{upstream}")
    return names
