"""Create a synthetic demo vault in the standard Nexo layout, for Nexo City demos, screenshots and tests.

    python3 city/tools/demo_vault.py DEST [--size small|medium]

DEST must not exist. The content is invented and deterministic (fixed seed): neutral areas, projects, references and
placeholder text. No name, note or path comes from a real vault. Open DEST in Obsidian, or run
`python3 city/tools/preview.py DEST` to see its city without Obsidian.
"""
import argparse
import random
import sys
from pathlib import Path

WORDS = ("model system data process network layer node link index record table graph tree signal value function method "
         "pattern test version file map route source note topic example case rule limit measure orbit lens light grain "
         "dough sensor circuit query cache").split()
AREAS = {
    "Astronomy": ["Constellations", "Telescopes", "Orbits", "Eclipses", "Dwarf planets", "Comets", "Nebulae", "Star charts"],
    "Photography": ["Exposure", "Composition", "Natural light", "Developing", "Lenses", "Night sky photos"],
    "Programming": ["Recursion", "Unit tests", "Version control", "Regular expressions", "Concurrency", "Data structures", "Complexity"],
    "Cooking": ["Fermentation", "Sourdough", "Stocks", "Spices", "Knife skills"],
}
TYPES = ("concept", "concept", "tool", "research", None)
PROJECTS = {"Urban garden": "active", "Sky map": "active", "Photo blog": "paused", "Recipe book": "done",
            "Weather station": "active", "Reading club": "paused"}
REFERENCES = ["Astronomy handbook", "Photography guide", "Python course", "Cookbook", "Star atlas", "Compost article",
              "Git documentation", "Exposure video", "Sensor tutorial", "Physics glossary", "Science magazine", "History podcast"]
SKILLS = {"capture": "Sorts what arrives in the Inbox into Knowledge and References.",
          "research": "Researches a topic and leaves a note in Knowledge, citing References.",
          "review": "Reviews Projects and Knowledge for broken links and stale notes."}


def create(dest, size="small"):
    """Write the demo vault into ``dest`` (which must not exist) and return its path."""
    root = Path(dest)
    if root.exists():
        raise FileExistsError("destination already exists: {}".format(root))
    rng = random.Random(20261220)
    medium = size == "medium"

    def text(paragraphs):
        return "\n\n".join(" ".join(rng.choice(WORDS) for _ in range(rng.randint(25, 60))).capitalize() + "."
                           for _ in range(paragraphs))

    def note(path, title, props=None, links=(), paragraphs=None):
        p = root / path
        p.parent.mkdir(parents=True, exist_ok=True)
        front = "".join("{}: {}\n".format(k, v) for k, v in (props or {}).items() if v is not None)
        body = "# {}\n\n{}\n".format(title, text(paragraphs or rng.randint(1, 8 if medium else 3)))
        if links:
            body += "\nSee also: " + ", ".join("[[{}]]".format(link) for link in links) + ".\n"
        p.write_text(("---\n" + front + "---\n\n" if front else "") + body, encoding="utf-8")

    areas = AREAS if medium else {k: v[:3] for k, v in list(AREAS.items())[:2]}
    projects = PROJECTS if medium else dict(list(PROJECTS.items())[:3])
    references = REFERENCES if medium else REFERENCES[:4]
    concepts = [topic for topics in areas.values() for topic in topics]

    note("Home.md", "Home", links=["30-Knowledge/Home", "20-Projects/Home", "10-Inbox/Inbox"], paragraphs=1)
    note("AGENTS.md", "Instructions for agents", paragraphs=2)
    for area, topics in areas.items():
        note("30-Knowledge/{}/Home.md".format(area), area, links=topics, paragraphs=1)
        for topic in topics:
            links = rng.sample(concepts, 2) + [rng.choice(list(projects)), rng.choice(references)]
            note("30-Knowledge/{}/{}.md".format(area, topic), topic, {"type": rng.choice(TYPES)}, links=[x for x in links if x != topic])
    note("30-Knowledge/Home.md", "Knowledge", links=list(areas), paragraphs=1)
    for name, status in projects.items():
        note("20-Projects/{}.md".format(name), name, {"status": status}, links=rng.sample(concepts, 3))
    if medium:
        for part in ("Plan", "Parts list", "Log"):
            note("20-Projects/Telescope build/{}.md".format(part), part, links=["Telescopes", "Star atlas"])
        note("20-Projects/Telescope build/Home.md", "Telescope build", {"status": "active"}, paragraphs=1)
    note("20-Projects/Home.md", "Projects", links=list(projects), paragraphs=1)
    for name in references:
        note("40-References/{}.md".format(name), name, {"type": "reference", "url": "https://example.com/" + name.lower().replace(" ", "-")},
             links=[rng.choice(concepts)])
    for i in range(1, (6 if medium else 3)):
        note("10-Inbox/Idea {}.md".format(i), "Idea {}".format(i), links=[rng.choice(concepts)], paragraphs=1)
    note("10-Inbox/Inbox.md", "Inbox", paragraphs=1)
    for i in range(1, (5 if medium else 2)):
        p = root / "50-Resources" / "Handout {}.pdf".format(i)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_bytes(b"%PDF-1.4\n% synthetic placeholder\n" + b"0" * rng.randint(2000, 60000))
    for folder in (("2024", "2025") if medium else ("2024",)):
        for i in range(1, 4):
            note("90-Archive/{}/Old note {}.md".format(folder, i), "Old note {}".format(i), paragraphs=2)
    for name in ("Note", "Project", "Reference"):
        note("00-System/Templates/{}.md".format(name), name + " template", paragraphs=1)
    note("00-System/Indexes/Knowledge.md", "Knowledge index", links=concepts[:10], paragraphs=1)
    note("00-System/README.md", "System", paragraphs=1)
    for name, description in (SKILLS.items() if medium else list(SKILLS.items())[:1]):
        p = root / "00-System" / "Skills" / name / "SKILL.md"
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text("---\nname: {}\ndescription: {}\n---\n\n# {}\n\n{}\n".format(name, description, name, text(1)), encoding="utf-8")
    return root


def main(argv):
    parser = argparse.ArgumentParser(description="Create a synthetic demo vault for Nexo City.")
    parser.add_argument("dest")
    parser.add_argument("--size", choices=("small", "medium"), default="small")
    args = parser.parse_args(argv)
    try:
        root = create(args.dest, args.size)
    except FileExistsError as exc:
        print("error: {}".format(exc), file=sys.stderr)
        return 2
    print("{}: {} files".format(root, sum(1 for p in root.rglob("*") if p.is_file())))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
