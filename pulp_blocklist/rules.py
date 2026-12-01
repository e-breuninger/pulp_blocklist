"""Blocklist rules and their matching, free of Django so it is unit-testable.

A blocklist file has one rule per line::

    <ecosystem>  <name>  [<versions>]  [# reason]

``versions`` is everything between the name and ``#``, written in the ecosystem's own
range syntax and evaluated by the ecosystem's own rules:

- python: PEP 440 specifiers as in pip (``<2.32.0``, ``>=2.0,<2.32.0``, ``==1.19.*``),
  via ``packaging``. A bare version means ``==``.
- npm: node-semver ranges (``^1.2.0``, ``>=1.0.0 <2.0.0``, ``1.0.0 || 2.0.0``), via
  ``univers``.
- maven: Maven version ranges (``[2.0-beta9,2.15.0)``, ``(,1.0],[1.2,)``), via
  ``univers``. A bare version means exactly that version.
- container: tags or digests, ``fnmatch`` globs allowed, alternatives separated by
  spaces (``1.19.* 1.20.0 sha256:...``). Image tags have no common ordering.

A missing ``versions`` column or ``*`` blocks every version.
"""

import fnmatch
from dataclasses import dataclass, field

from packaging.specifiers import InvalidSpecifier, SpecifierSet
from packaging.utils import canonicalize_name
from packaging.version import InvalidVersion, Version
from univers.version_range import MavenVersionRange, NpmVersionRange

ECOSYSTEM_ALIASES = {
    "python": "python",
    "pypi": "python",
    "npm": "npm",
    "maven": "maven",
    "container": "container",
    "docker": "container",
    "oci": "container",
}
ECOSYSTEMS = ("python", "npm", "maven", "container")


class InvalidRule(ValueError):
    """A blocklist rule that cannot be understood."""


def normalize_name(ecosystem, name):
    """Normalize a package name the way the ecosystem compares names."""
    if ecosystem == "python":
        return canonicalize_name(name)
    if ecosystem == "maven":
        return name
    return name.lower()


def _python_matcher(text):
    if text[0].isdigit():
        text = f"=={text}"
    try:
        specifiers = SpecifierSet(text)
    except InvalidSpecifier as exc:
        raise InvalidRule(f"invalid PEP 440 specifier {text!r}") from exc

    def matches(version):
        try:
            return specifiers.contains(Version(version), prereleases=True)
        except InvalidVersion:
            return False

    return matches


def _univers_matcher(range_class, text):
    try:
        version_range = range_class.from_native(text)
    except Exception as exc:  # univers raises a variety of exceptions on bad input
        raise InvalidRule(f"invalid {range_class.scheme} range {text!r}: {exc}") from exc
    if not [c for c in version_range.constraints if c is not None and c.version is not None]:
        raise InvalidRule(f"{range_class.scheme} range {text!r} matches no version")

    def matches(version):
        try:
            return version_range.version_class(version) in version_range
        except Exception:  # an unparsable requested version is not blocked
            return False

    return matches


def _maven_matcher(text):
    # A bare Maven version is a "soft" requirement, block exactly that version
    if not text.startswith(("[", "(")):
        text = f"[{text}]"
    return _univers_matcher(MavenVersionRange, text)


def _container_matcher(text):
    patterns = text.split()

    def matches(version):
        return any(fnmatch.fnmatchcase(version, pattern) for pattern in patterns)

    return matches


_MATCHERS = {
    "python": _python_matcher,
    "npm": lambda text: _univers_matcher(NpmVersionRange, text),
    "maven": _maven_matcher,
    "container": _container_matcher,
}


def _match_all(version):
    return True


@dataclass(frozen=True)
class Rule:
    ecosystem: str
    name: str
    versions: str = "*"
    reason: str = ""
    matches_version: object = field(default=_match_all, compare=False, repr=False)

    @classmethod
    def from_config(cls, entry):
        if not isinstance(entry, dict):
            raise InvalidRule(f"rule must be a mapping, got {entry!r}")
        ecosystem = ECOSYSTEM_ALIASES.get(str(entry.get("ecosystem", "")).lower())
        if ecosystem is None:
            raise InvalidRule(
                f"unknown ecosystem {entry.get('ecosystem')!r}, "
                f"expected one of {sorted(ECOSYSTEM_ALIASES)}"
            )
        name = entry.get("name")
        if not isinstance(name, str) or not name:
            raise InvalidRule(f"rule needs a name: {entry!r}")
        versions = str(entry.get("versions") or "*").strip() or "*"
        matcher = _match_all if versions == "*" else _MATCHERS[ecosystem](versions)
        return cls(
            ecosystem=ecosystem,
            name=normalize_name(ecosystem, name),
            versions=versions,
            reason=str(entry.get("reason") or ""),
            matches_version=matcher,
        )

    def matches_name(self, name):
        if _is_glob(self.name):
            return fnmatch.fnmatchcase(name, self.name)
        return name == self.name


def _is_glob(value):
    return any(c in value for c in "*?[")


class Blocklist:
    """Compiled rules, indexed by ecosystem."""

    def __init__(self, entries):
        self.rules = {}
        for entry in entries or []:
            rule = Rule.from_config(entry)
            self.rules.setdefault(rule.ecosystem, []).append(rule)

    def __bool__(self):
        return bool(self.rules)

    def has(self, ecosystem):
        return ecosystem in self.rules

    def match(self, ecosystem, names, version):
        """Return the first rule blocking any of ``names`` at ``version``, or None.

        ``names`` may be a single name or several candidates (container repositories
        are tried with and without their distribution prefix).
        """
        if isinstance(names, str):
            names = [names]
        candidates = [normalize_name(ecosystem, n) for n in names]
        for rule in self.rules.get(ecosystem, ()):
            if any(rule.matches_name(n) for n in candidates) and rule.matches_version(version):
                return rule
        return None


def parse_line(line):
    """Parse one blocklist file line into a rule entry, None for blank and comment lines."""
    content, _, reason = line.partition("#")
    fields = content.split(None, 2)
    if not fields:
        return None
    if len(fields) < 2:
        raise InvalidRule(
            f"expected '<ecosystem> <name> [<versions>] [# reason]', got {line.strip()!r}"
        )
    entry = {
        "ecosystem": fields[0],
        "name": fields[1],
        "versions": fields[2].strip() if len(fields) == 3 else "*",
        "reason": reason.strip(),
    }
    Rule.from_config(entry)
    return entry


def parse_text(text):
    """Parse a blocklist file. Returns the Blocklist of all valid lines and the errors.

    Invalid lines are reported as ``(line_number, message)`` and skipped, so one typo
    does not disable the rest of the list.
    """
    entries, errors = [], []
    for number, line in enumerate(text.splitlines(), start=1):
        try:
            entry = parse_line(line)
        except InvalidRule as exc:
            errors.append((number, str(exc)))
            continue
        if entry is not None:
            entries.append(entry)
    return Blocklist(entries), errors
