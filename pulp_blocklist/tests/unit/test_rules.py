import pytest

from pulp_blocklist.rules import Blocklist, InvalidRule


def blocked(ecosystem, versions, version, name="pkg"):
    rules = Blocklist([{"ecosystem": ecosystem, "name": name, "versions": versions}])
    return rules.match(ecosystem, name, version) is not None


@pytest.mark.parametrize(
    ("versions", "version", "expected"),
    [
        ("==1.16.0", "1.16.0", True),
        ("1.16.0", "1.16.0", True),
        ("1.16.0", "1.17.0", False),
        ("<2.32.0", "2.31.0", True),
        ("<2.32.0", "2.32.0", False),
        ("<2.32.0", "2.31.0rc1", True),
        (">=2.0,<2.32.0", "1.9", False),
        ("==1.19.*", "1.19.4", True),
        ("==1.19.*", "1.20", False),
        ("!=1.0", "1.0", False),
        ("<2.0", "not-a-version", False),
    ],
)
def test_python(versions, version, expected):
    assert blocked("python", versions, version) is expected


@pytest.mark.parametrize(
    ("versions", "version", "expected"),
    [
        ("3.3.6", "3.3.6", True),
        ("3.3.6", "3.3.5", False),
        ("<1.3.0", "1.2.0", True),
        ("<1.3.0", "1.3.0", False),
        ("^1.2.0", "1.5.0", True),
        ("^1.2.0", "2.0.0", False),
        ("~1.2.0", "1.3.0", False),
        (">=1.0.0 <2.0.0", "1.5.0", True),
        ("1.0.0 || 2.0.0", "2.0.0", True),
        ("1.0.0 || 2.0.0", "1.5.0", False),
        ("1.2.0 - 1.4.0", "1.4.0", True),
        ("1.2.x", "1.2.7", True),
        ("<1.3.0", "not-a-version", False),
    ],
)
def test_npm(versions, version, expected):
    assert blocked("npm", versions, version) is expected


@pytest.mark.parametrize(
    ("versions", "version", "expected"),
    [
        ("[2.0-beta9,2.15.0)", "2.14.1", True),
        ("[2.0-beta9,2.15.0)", "2.15.0", False),
        ("2.14.1", "2.14.1", True),
        ("2.14.1", "2.14.0", False),
        ("[1.0]", "1.0", True),
        ("(,1.0],[1.2,)", "1.1", False),
        ("(,1.0],[1.2,)", "1.3", True),
        # Maven ordering: a snapshot comes before its release
        ("[1.0,2.0)", "1.0-SNAPSHOT", False),
        ("[1.0,2.0)", "2.0-SNAPSHOT", True),
    ],
)
def test_maven(versions, version, expected):
    assert blocked("maven", versions, version) is expected


@pytest.mark.parametrize(
    ("versions", "version", "expected"),
    [
        ("1.19.0", "1.19.0", True),
        ("1.19.*", "1.19.0-alpine", True),
        ("1.19.* 1.20.0", "1.20.0", True),
        ("1.19.* 1.20.0", "1.21.0", False),
        ("sha256:abc", "sha256:abc", True),
    ],
)
def test_container(versions, version, expected):
    assert blocked("container", versions, version) is expected


@pytest.mark.parametrize("versions", [None, "", "*"])
def test_all_versions(versions):
    for ecosystem in ("python", "npm", "maven", "container"):
        assert blocked(ecosystem, versions, "1.0")


def test_python_names_are_canonicalized():
    rules = Blocklist([{"ecosystem": "pypi", "name": "Foo_Bar"}])
    assert rules.match("python", "foo-bar", "1.0")
    assert rules.match("python", "foo.bar", "1.0")


def test_glob_names():
    rules = Blocklist([{"ecosystem": "maven", "name": "org.apache.logging.log4j:*"}])
    assert rules.match("maven", "org.apache.logging.log4j:log4j-core", "2.14.1")
    assert not rules.match("maven", "org.slf4j:slf4j-api", "2.0.0")


def test_ecosystems_are_separate():
    rules = Blocklist([{"ecosystem": "npm", "name": "requests"}])
    assert not rules.match("python", "requests", "1.0")
    assert rules.has("npm")
    assert not rules.has("python")


def test_any_candidate_name():
    rules = Blocklist([{"ecosystem": "docker", "name": "library/nginx", "versions": "1.19.0"}])
    assert rules.match("container", ["docker/library/nginx", "library/nginx"], "1.19.0")


def test_reason():
    rules = Blocklist([{"ecosystem": "npm", "name": "x", "reason": "CVE-1"}])
    assert rules.match("npm", "x", "1").reason == "CVE-1"


def test_empty_is_falsy():
    assert not Blocklist([])
    assert not Blocklist(None)


@pytest.mark.parametrize(
    "entry",
    [
        "requests",
        {"ecosystem": "rubygems", "name": "x"},
        {"ecosystem": "npm"},
        {"ecosystem": "python", "name": "x", "versions": "~>1.0"},
        {"ecosystem": "npm", "name": "x", "versions": ">=banana"},
        {"ecosystem": "maven", "name": "x", "versions": "[1.0,"},
    ],
)
def test_invalid(entry):
    with pytest.raises(InvalidRule):
        Blocklist([entry])
