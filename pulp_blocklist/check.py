"""Validate blocklist files without a Pulp installation, e.g. in CI.

python -m pulp_blocklist.check blocklist.txt [...]
"""

import sys

from .rules import parse_text


def main(argv=None):
    paths = sys.argv[1:] if argv is None else argv
    if not paths:
        print("usage: python -m pulp_blocklist.check FILE [FILE ...]", file=sys.stderr)
        return 2
    failed = False
    for path in paths:
        with open(path, encoding="utf-8") as fp:
            blocklist, errors = parse_text(fp.read())
        for number, message in errors:
            print(f"{path}:{number}: {message}", file=sys.stderr)
        failed |= bool(errors)
        count = sum(len(rules) for rules in blocklist.rules.values())
        print(f"{path}: {count} rules, {len(errors)} errors")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
