"""Print the CHANGELOG section for one version, for a GitHub release body.

Usage: python scripts/release_notes.py v1.1.4 > release-notes.md
"""
import os
import re
import sys


def notes(version):
    version = version.lstrip("v").strip()
    path = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                        "CHANGELOG.md")
    with open(path, encoding="utf-8") as f:
        text = f.read()
    match = re.search(r"^## " + re.escape(version) + r"\b(.*?)(?=^## |\Z)",
                      text, re.S | re.M)
    if not match:
        return "See CHANGELOG.md for the changes in this release."
    return match.group(1).strip() + "\n"


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Give a version, for example v1.1.4", file=sys.stderr)
        raise SystemExit(2)
    print(notes(sys.argv[1]))
