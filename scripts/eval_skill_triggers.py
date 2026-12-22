"""Ask a model which skill it would load for each request in tests/fixtures/skill-triggers.json (maintainers only).

A skill is useful only if agents pick it at the right moment, and agents pick from the descriptions alone. This script
shows a model those descriptions (plus a few skills of other tools as competitors) and compares its picks with the
expected ones. It sends only the shipped descriptions and the synthetic requests.

    python scripts/eval_skill_triggers.py --command "claude -p --model haiku" [--runs 3] [--data DIR] [--json]

--command   any command that reads a prompt on standard input and prints the answer
--data      another package data folder, to compare with an earlier version (default: src/nexo/data)

Exit code 1 when a request is misrouted in most runs. Results vary between models and runs: use them to compare two
versions of the descriptions, not as an absolute score.
"""

import argparse
import concurrent.futures
import json
import re
import shlex
import subprocess
import sys
import tomllib
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
CASES = REPO / "tests" / "fixtures" / "skill-triggers.json"


def descriptions(data):
    """{skill id: description} of every skill in the catalog of a package data folder."""
    catalog = tomllib.loads((data / "catalog.toml").read_text(encoding="utf-8"))
    found = {}
    for cid, component in catalog["component"].items():
        if component["kind"] == "skill":
            text = (data / component["path"] / "SKILL.md").read_text(encoding="utf-8")
            found[cid] = re.search(r"^description: (.+)$", text, re.M).group(1)
    return found


def build_prompt(skills, cases):
    listing = "\n".join("- {}: {}".format(name, text) for name, text in skills.items())
    asks = "\n".join("{}. {}".format(number, case["ask"]) for number, case in enumerate(cases, 1))
    return (
        "You are an AI agent that can load these skills:\n\n{}\n\nEach line below is the first message of a separate "
        "conversation. For each one decide which single skill you would load, or \"none\" if you would just answer or "
        "act without one. Do not use tools and do not carry out the requests.\n\n{}\n\nAnswer only with a JSON object "
        "from the number of each line to the skill name, for example {{\"1\": \"none\"}}."
    ).format(listing, asks)


def ask(command, prompt):
    proc = subprocess.run(shlex.split(command), input=prompt, capture_output=True, text=True, timeout=600)
    match = re.search(r"\{.*\}", proc.stdout, re.S)
    if proc.returncode != 0 or not match:
        raise SystemExit("The command gave no usable answer (exit {}): {}".format(
            proc.returncode, (proc.stderr or proc.stdout).strip()[:500]))
    return json.loads(match.group(0))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--command", required=True)
    parser.add_argument("--runs", type=int, default=1)
    parser.add_argument("--data", type=Path, default=REPO / "src" / "nexo" / "data")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    spec = json.loads(CASES.read_text(encoding="utf-8"))
    cases = spec["cases"]
    prompt = build_prompt({**descriptions(args.data), **spec["distractors"]}, cases)
    with concurrent.futures.ThreadPoolExecutor(max_workers=3) as pool:
        answers = list(pool.map(lambda _: ask(args.command, prompt), range(args.runs)))
    missed = []
    hits = 0
    for number, case in enumerate(cases, 1):
        picks = [str(answer.get(str(number), "no answer")) for answer in answers]
        right = sum(pick in case["expect"] for pick in picks)
        hits += right
        if right < len(picks):
            missed.append({"ask": case["ask"], "expect": case["expect"], "picked": picks, "failed": right * 2 <= len(picks)})
    report = {"cases": len(cases), "runs": args.runs, "accuracy": round(hits / (len(cases) * args.runs), 3), "missed": missed}
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print("{:.1%} of {} requests × {} runs".format(report["accuracy"], len(cases), args.runs))
        for item in missed:
            print("- {!r}: expected {}, picked {}".format(item["ask"], " or ".join(item["expect"]), ", ".join(item["picked"])))
    return 1 if any(item["failed"] for item in missed) else 0


if __name__ == "__main__":
    sys.exit(main())
