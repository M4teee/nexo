"""Rewrite README.md links and images to absolute GitHub URLs, for the PyPI long description.

    python3 scripts/absolute_readme_links.py OWNER REPOSITORY TAG [README]

PyPI cannot resolve the README's relative paths. Run this only on a temporary export of a release tag (never on the
working tree): images point to raw.githubusercontent.com and links to github.com, both pinned to TAG, so they exist
only after the repository and the tag are public. See "Releasing" in CONTRIBUTING.md.
"""
import re
import sys
from pathlib import Path


def rewrite(text, owner, repo, tag):
    raw = "https://raw.githubusercontent.com/{}/{}/{}/".format(owner, repo, tag)
    blob = "https://github.com/{}/{}/blob/{}/".format(owner, repo, tag)
    text = re.sub(r'(src|srcset)="(?!https?:)([^"]+)"', lambda m: '{}="{}{}"'.format(m.group(1), raw, m.group(2)), text)
    text = re.sub(r'href="(?!https?:|#|mailto:)([^"]+)"', lambda m: 'href="{}{}"'.format(blob, m.group(1)), text)
    return re.sub(r"\]\((?!https?:|#|mailto:)([^)\s]+)\)", lambda m: "]({}{})".format(blob, m.group(1)), text)


def main(argv):
    if len(argv) not in (3, 4):
        sys.exit(__doc__)
    owner, repo, tag = argv[:3]
    path = Path(argv[3] if len(argv) == 4 else "README.md")
    path.write_text(rewrite(path.read_text(encoding="utf-8"), owner, repo, tag), encoding="utf-8")
    print("rewrote", path)


if __name__ == "__main__":
    main(sys.argv[1:])
