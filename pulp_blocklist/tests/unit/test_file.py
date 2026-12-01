from pathlib import Path

import pytest

from pulp_blocklist.check import main
from pulp_blocklist.rules import InvalidRule, parse_line, parse_text

EXAMPLE = """
# ecosystem  name                                  versions              # reason
pypi         requests                              <2.32.0               # CVE-2024-35195
npm          event-stream                          3.3.6                 # malicious
npm          ua-parser-js                          0.7.29 || 0.8.0 || 1.0.0
maven        org.apache.logging.log4j:log4j-core   [2.0-beta9,2.15.0)    # CVE-2021-44228
container    library/nginx                         1.19.* 1.20.0
npm          hijacked                                                    # every version
npm          all-star                              *
"""


def test_example():
    blocklist, errors = parse_text(EXAMPLE)
    assert errors == []
    assert blocklist.match("python", "requests", "2.31.0").reason == "CVE-2024-35195"
    assert not blocklist.match("python", "requests", "2.32.0")
    assert blocklist.match("npm", "event-stream", "3.3.6")
    assert blocklist.match("npm", "ua-parser-js", "0.8.0")
    assert not blocklist.match("npm", "ua-parser-js", "0.7.30")
    assert blocklist.match("maven", "org.apache.logging.log4j:log4j-core", "2.14.1")
    assert not blocklist.match("maven", "org.apache.logging.log4j:log4j-core", "2.15.0")
    assert blocklist.match("container", "library/nginx", "1.20.0")
    assert blocklist.match("container", "library/nginx", "1.19.4")
    assert not blocklist.match("container", "library/nginx", "1.21.0")
    assert blocklist.match("npm", "hijacked", "9.9.9").reason == "every version"
    assert blocklist.match("npm", "all-star", "1.0.0")


@pytest.mark.parametrize("line", ["", "   ", "# only a comment"])
def test_ignored_lines(line):
    assert parse_line(line) is None


@pytest.mark.parametrize("line", ["npm", "rubygems rails", "pypi requests ~>1.0"])
def test_invalid_lines(line):
    with pytest.raises(InvalidRule):
        parse_line(line)


def test_invalid_lines_are_skipped():
    blocklist, errors = parse_text("npm a 1.0.0\npypi b ~>1.0\nnpm c\n")
    assert [number for number, _ in errors] == [2]
    assert blocklist.match("npm", "a", "1.0.0")
    assert blocklist.match("npm", "c", "2.0.0")
    assert not blocklist.has("python")


def test_check_cli(tmp_path, capsys):
    good = tmp_path / "good.txt"
    good.write_text(EXAMPLE)
    bad = tmp_path / "bad.txt"
    bad.write_text("pypi x ~>1.0\n")
    assert main([str(good)]) == 0
    assert main([str(good), str(bad)]) == 1
    assert f"{bad}:1:" in capsys.readouterr().err


def test_example_file_is_valid():
    path = Path(__file__).parents[3] / "docs" / "example-blocklist.txt"
    blocklist, errors = parse_text(path.read_text())
    assert errors == []
    assert blocklist.match("npm", "ua-parser-js", "0.7.29")
    assert not blocklist.match("npm", "ua-parser-js", "0.7.30")
    assert blocklist.match("maven", "org.apache.logging.log4j:log4j-core", "2.14.1")
    assert not blocklist.match("maven", "org.apache.logging.log4j:log4j-core", "2.17.1")
