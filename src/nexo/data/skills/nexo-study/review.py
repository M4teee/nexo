"""Question bank with spaced review, kept in one Markdown note that the student can also read and edit.

Usage:
    python3 review.py add NOTE --question TEXT --answer TEXT [--source TEXT] [--mistake TEXT] [--topic TEXT]
    python3 review.py due NOTE [--topic TEXT] [--limit N]
    python3 review.py answer NOTE ID right|partial|wrong [--mistake TEXT] [--exam YYYY-MM-DD]
    python3 review.py stats NOTE

Every command prints JSON and accepts --today YYYY-MM-DD. Standard library only. Only the lines of the question that
changes are rewritten; everything else in the note stays as it is. `due` does not print the answers, so that the student recalls them first
(--answers includes them). Exit codes: 0 ok, 2 bad input.
"""

import argparse
import datetime
import json
import os
import re
import sys
import tempfile
from pathlib import Path

INTERVALS = (2, 5, 10, 17, 30)  # days until the next review after 1, 2, 3... right answers in a row
HEADER = "---\ntype: study\nstatus: active\n---\n\n# Review questions\n\n" \
         "One block per question. Edit the text freely; keep the `Q` number and the field names.\n"
HEADING = re.compile(r"^## Q(\d+) · (.+)$")
FIELD = re.compile(r"^- (answer|topic|source|mistake|streak|misses|due): ?(.*)$")
FENCE = re.compile(r"^ {0,3}(`{3,}(?=[^`]*$)|~{3,})")  # a line that opens or closes a code block
FIELDS = ("answer", "topic", "source", "mistake", "streak", "misses", "due")


class ReviewError(Exception):
    pass


def one_line(text):
    return " ".join((text or "").split())


def parse(text):
    """Questions of the note: {number: {question, fields, line numbers}}. Raises on a block that cannot be scheduled."""
    questions, current, fence, opened = {}, None, "", 0
    for index, line in enumerate(text.lstrip("\ufeff").split("\n")):
        mark = FENCE.match(line)
        if fence:
            if mark and mark.group(1).startswith(fence) and not line[mark.end():].strip():
                fence = ""
            continue
        if mark:
            fence, opened = mark.group(1), index + 1
            continue
        heading = HEADING.match(line)
        if heading:
            number = int(heading.group(1))
            if number in questions:
                raise ReviewError("Q{} appears twice; give one of them a new number".format(number))
            current = questions[number] = {"question": heading.group(2).strip(), "at": index, "lines": {}}
            continue
        if re.match(r"#{1,6}\s", line):  # another section; "#tag" is not one
            current = None
        field = FIELD.match(line) if current else None
        if field and field.group(1) not in current["lines"]:
            current[field.group(1)] = field.group(2).strip()
            current["lines"][field.group(1)] = index
    if fence:
        raise ReviewError("the code block opened on line {} is not closed".format(opened))
    for number, item in questions.items():
        try:
            item["due"] = datetime.date.fromisoformat(item.get("due", ""))
            item["streak"], item["misses"] = int(item.get("streak") or 0), int(item.get("misses") or 0)
            if min(item["streak"], item["misses"]) < 0:
                raise ValueError("a count below zero")
        except ValueError as exc:
            raise ReviewError("Q{} has an invalid due date, streak or misses: {}".format(number, exc)) from exc
    return questions


def read(note):
    """The text with \\n line ends; write() restores the ones of the file."""
    return note.read_bytes().decode("utf-8").replace("\r\n", "\n")


def write(note, text, seen):
    """Replace the note atomically, keeping its line ends and permissions, unless it changed since it was read."""
    if (read(note) if note.exists() else None) != seen:
        raise ReviewError("{} changed while it was being updated; run the command again".format(note))
    if note.exists() and b"\r\n" in note.read_bytes():
        text = text.replace("\n", "\r\n")
    fd, tmp = tempfile.mkstemp(prefix=".review-", dir=note.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="") as handle:
            handle.write(text)
        os.chmod(tmp, note.stat().st_mode & 0o777 if note.exists() else 0o644)
        os.replace(tmp, note)
    except BaseException:
        os.unlink(tmp)
        raise


def public(number, item, answers=False):
    keys = ("question", "topic", "source", "mistake", "streak", "misses") + (("answer",) if answers else ())
    return {"id": "Q{}".format(number), "due": item["due"].isoformat(), **{key: item[key] for key in keys if item.get(key) not in (None, "")}}


def add(note, args, today):
    seen = read(note) if note.exists() else None
    text = HEADER if seen is None else seen
    questions = parse(text)
    question, answer = one_line(args.question), one_line(args.answer)
    if not question or not answer:
        raise ReviewError("a question and its answer are required")
    for number, item in questions.items():
        if item["question"].casefold() == question.casefold():
            raise ReviewError("Q{} already asks that".format(number))
    number = max(questions, default=0) + 1
    values = {"answer": answer, "topic": one_line(args.topic), "source": one_line(args.source),
              "mistake": one_line(args.mistake), "streak": "0", "misses": "1" if one_line(args.mistake) else "0",
              "due": (today + datetime.timedelta(days=1)).isoformat()}
    block = ["## Q{} · {}".format(number, question)] + ["- {}: {}".format(key, values[key]) for key in FIELDS if values[key]]
    note.parent.mkdir(exist_ok=True)
    write(note, text.rstrip("\n") + "\n\n" + "\n".join(block) + "\n", seen)
    return {"added": "Q{}".format(number), "due": values["due"]}


def due(note, args, today):
    if args.limit < 1:
        raise ReviewError("--limit must be at least 1")
    items = [(number, item) for number, item in parse(read(note)).items()
             if item["due"] <= today and (not args.topic or args.topic.casefold() in item.get("topic", "").casefold())]
    items.sort(key=lambda pair: (-pair[1]["misses"], pair[1]["due"], pair[0]))
    return {"due": len(items), "questions": [public(number, item, args.answers) for number, item in items[:args.limit]]}


def answer(note, args, today):
    text = read(note)
    questions = parse(text)
    match = re.fullmatch(r"[Qq]?(\d+)", args.id)
    item = questions.get(int(match.group(1))) if match else None
    if item is None:
        raise ReviewError("there is no question {}".format(args.id))
    if args.result == "right":
        item["streak"] += 1
        days = INTERVALS[min(item["streak"], len(INTERVALS)) - 1]
    else:
        item["streak"] = 0 if args.result == "wrong" else item["streak"]
        item["misses"] += args.result == "wrong"
        days = 1 if args.result == "wrong" else 2
    item["due"] = today + datetime.timedelta(days=days)
    if args.exam:
        last = datetime.date.fromisoformat(args.exam) - datetime.timedelta(days=1)
        if today < last:
            item["due"] = min(item["due"], last)  # one more look before the exam
    changes = {"streak": str(item["streak"]), "misses": str(item["misses"]), "due": item["due"].isoformat()}
    if one_line(args.mistake):
        changes["mistake"] = one_line(args.mistake)
    lines, missing = text.split("\n"), []
    for key, value in changes.items():
        entry = "- {}: {}".format(key, value)
        if key in item["lines"]:
            lines[item["lines"][key]] = entry
        else:
            missing.append(entry)
    lines[item["at"] + 1:item["at"] + 1] = missing
    write(note, "\n".join(lines), text)
    return {**public(int(match.group(1)), item, answers=True), **({"mistake": changes["mistake"]} if "mistake" in changes else {})}


def stats(note, args, today):
    questions = parse(read(note))
    topics = {}
    for item in questions.values():
        topic = topics.setdefault(item.get("topic") or "(no topic)", {"questions": 0, "due": 0, "misses": 0})
        topic["questions"] += 1
        topic["due"] += item["due"] <= today
        topic["misses"] += item["misses"]
    return {"questions": len(questions), "due": sum(topic["due"] for topic in topics.values()),
            "next": min((item["due"].isoformat() for item in questions.values()), default=None), "topics": topics}


def main(argv=None):
    parser = argparse.ArgumentParser(prog="review.py", description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    for name, run in (("add", add), ("due", due), ("answer", answer), ("stats", stats)):
        sub = commands.add_parser(name)
        sub.set_defaults(run=run)
        sub.add_argument("note", type=Path)
        sub.add_argument("--today", default=None)
        if name == "add":
            sub.add_argument("--question", required=True)
            sub.add_argument("--answer", required=True)
            sub.add_argument("--source")
        if name == "due":
            sub.add_argument("--limit", type=int, default=10)
            sub.add_argument("--answers", action="store_true")
        if name in ("add", "due"):
            sub.add_argument("--topic")
        if name == "answer":
            sub.add_argument("id")
            sub.add_argument("result", choices=("right", "partial", "wrong"))
            sub.add_argument("--exam")
        if name in ("add", "answer"):
            sub.add_argument("--mistake")
    args = parser.parse_args(argv)
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):  # its default there is not UTF-8
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        today = datetime.date.fromisoformat(args.today) if args.today else datetime.date.today()
        if args.command != "add" and not args.note.is_file():
            raise ReviewError("there is no question bank at {}".format(args.note))
        print(json.dumps(args.run(args.note, args, today), ensure_ascii=False))
        return 0
    except (ReviewError, ValueError, OSError) as exc:
        print("review.py: {}".format(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
