"""Bounded Markdown context packs."""

import re
from pathlib import Path

from .paths import checked_target
from .privacy import redact

MAX_CONTEXT_FILE_BYTES = 32 * 1024
VAULT_CONTEXT_FILES = ("AGENTS.md", "Home.md", "00-System/README.md", "00-System/Indexes/Knowledge.md", "00-System/Indexes/References.md")


def bounded_file_text(root, relative, limit=MAX_CONTEXT_FILE_BYTES):
    """Read at most ``limit`` bytes of a regular file; None when absent."""
    path = checked_target(root, relative)
    if not path.is_file():
        return None
    with path.open("rb") as stream:
        raw = stream.read(limit + 1)
    if len(raw) <= limit:
        return raw.decode("utf-8", "replace")
    # Drop a multi-byte character split by the limit instead of emitting U+FFFD.
    return raw[:limit].decode("utf-8", "ignore") + "\n[truncated by Nexo context limit]\n"


def fenced(text):
    """Text of others inside a pack for an agent: a fence longer than any it contains, so it cannot close it."""
    longest = max((len(run) for run in re.findall(r"`{3,}", text)), default=2)
    fence = "`" * (longest + 1)
    return "{}text\n{}\n{}".format(fence, text.rstrip(), fence)


def vault_context(root):
    from .vault import validate_vault

    root = Path(root)
    validate_vault(root)
    sections, hidden = ["# Nexo vault context", ""], set()
    for relative in VAULT_CONTEXT_FILES:
        content = bounded_file_text(root, relative)
        if content is not None:
            content, kinds = redact(content)
            hidden.update(kinds)
            sections.extend(["## {}".format(relative), "", content.strip(), ""])
    if hidden:
        sections.append("[Nexo redacted what looks like a credential: {}]".format(", ".join(sorted(hidden))))
    return "\n".join(sections).rstrip() + "\n"
