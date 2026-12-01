import pytest

from pulp_blocklist.paths import container_names, parse


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("requests-2.31.0-py3-none-any.whl", ("requests", "2.31.0")),
        ("requests-2.31.0-py3-none-any.whl.metadata", ("requests", "2.31.0")),
        ("Django-4.2.0.tar.gz", ("django", "4.2.0")),
        ("zope.interface-6.0-cp311-cp311-manylinux_2_17_x86_64.whl", ("zope-interface", "6.0")),
        ("python-dateutil-2.8.2.tar.gz", ("python-dateutil", "2.8.2")),
        ("simple/requests/", None),
        ("pypi/requests/json", None),
    ],
)
def test_python(path, expected):
    assert parse("python", path) == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        ("lodash/-/lodash-4.17.21.tgz", ("lodash", "4.17.21")),
        ("@types/node/-/node-20.1.0.tgz", ("@types/node", "20.1.0")),
        ("left-pad-2/-/left-pad-2-1.0.0-beta.1.tgz", ("left-pad-2", "1.0.0-beta.1")),
        ("lodash", None),
        ("@types/node", None),
    ],
)
def test_npm(path, expected):
    assert parse("npm", path) == expected


@pytest.mark.parametrize(
    ("path", "expected"),
    [
        (
            "org/apache/logging/log4j/log4j-core/2.14.1/log4j-core-2.14.1.jar",
            ("org.apache.logging.log4j:log4j-core", "2.14.1"),
        ),
        (
            "org/apache/logging/log4j/log4j-core/2.14.1/log4j-core-2.14.1.pom.sha1",
            ("org.apache.logging.log4j:log4j-core", "2.14.1"),
        ),
        ("org/apache/logging/log4j/log4j-core/maven-metadata.xml", None),
        ("org/apache/logging/log4j/log4j-core/2.14.1/", None),
    ],
)
def test_maven(path, expected):
    assert parse("maven", path) == expected


def test_unknown_ecosystem():
    assert parse("file", "anything") is None


def test_container_names():
    bases = ["docker", "docker/library/nginx", "oct"]
    assert container_names("docker/library/nginx", bases) == [
        "docker/library/nginx",
        "library/nginx",
    ]
    assert container_names("docker/nginx", bases) == ["docker/nginx", "nginx", "library/nginx"]
    assert container_names("other/x", bases) == ["other/x"]
