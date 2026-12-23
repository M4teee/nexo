#!/usr/bin/env python3
"""Write the synopsis of docs/reference/cli.md from the command-line parser, so the two cannot drift apart.

    python3 scripts/build_cli_reference.py           # rewrite the synopsis
    python3 scripts/build_cli_reference.py --check   # exit 1 if it is out of date
"""

import argparse
import sys
import textwrap
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REFERENCE = ROOT / "docs" / "reference" / "cli.md"
START, END = "## Synopsis\n", "\n```\n"
SKIPPED = {"help", "json"}  # said once for every command
sys.path.insert(0, str(ROOT / "src"))

from nexo.cli import build_parser  # noqa: E402


def _value(action):
    if action.choices:
        return "{" + ",".join(str(choice) for choice in action.choices) + "}"
    name = action.metavar or action.dest.upper()
    return " ".join(name) if isinstance(name, tuple) else name


def _words(action):
    if not action.option_strings:
        value = _value(action)
        return {"?": "[{}]", "*": "[{} ...]"}.get(action.nargs, "{}").format(value)
    word = action.option_strings[-1]
    if action.nargs != 0:
        word += " " + _value(action)
    if isinstance(action, argparse._AppendAction) or action.nargs in ("+", "*"):
        word += " ..."
    return word if action.required else "[{}]".format(word)


def commands(parser):
    """Every command that runs something, as (name, its options and arguments)."""
    groups = [action for action in parser._actions if isinstance(action, argparse._SubParsersAction)]
    if not groups or not groups[0].required:
        actions = [a for a in parser._actions if a.dest not in SKIPPED and not isinstance(a, argparse._SubParsersAction)
                   and a.help != argparse.SUPPRESS and not isinstance(a, argparse._VersionAction)]
        if groups or parser.get_default("handler") or len(parser.prog.split()) > 1:
            yield parser.prog, [_words(a) for a in sorted(actions, key=lambda a: not a.option_strings)]
    for group in groups:
        for child in dict.fromkeys(group.choices.values()):
            yield from commands(child)


def synopsis():
    blocks, family = [["nexo [--version] COMMAND ..."]], None
    for name, words in commands(build_parser()):
        group = name.split()[1] if len(name.split()) > 2 else ""  # commands of a single word go together
        if group != family:
            family = group
            blocks.append([])
        # an option and its value stay on the same line
        text = " ".join([name.replace(" ", "\0")] + [word.replace(" ", "\0") for word in words])
        lines = textwrap.wrap(text, 110, subsequent_indent="    ", break_long_words=False, break_on_hyphens=False)
        blocks[-1] += [line.replace("\0", " ") for line in lines]
    return "\n\n".join("\n".join(block) for block in blocks)


def render(text):
    head, rest = text.split(START, 1)
    tail = rest[rest.index("```text\n"):]
    return (head + START + "\nWritten from the parser by `scripts/build_cli_reference.py`. Every command also accepts `-h`/`--help`, and every "
            "command except `nexo run` accepts `--json`.\n\n```text\n" + synopsis() + tail[tail.index(END):])


def main(argv):
    text = REFERENCE.read_text(encoding="utf-8")
    new = render(text)
    if "--check" in argv:
        if new != text:
            print("The synopsis of docs/reference/cli.md is out of date: run python3 scripts/build_cli_reference.py", file=sys.stderr)
            return 1
        return 0
    REFERENCE.write_text(new, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
