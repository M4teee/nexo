"""The skills as a set: what ships, what the descriptions cost, and whether requests reach the right one."""

import json
import math
import re
import tomllib
import unittest
from collections import Counter
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "src" / "nexo" / "data"
LISTING_BUDGET = 7500  # characters: agents load every description in every session and shorten them past a limit
LISTED = re.compile(r"\bnexo-(?!new\b|project\.toml)[a-z]+(?:-[a-z]+)*\b")


def load():
    catalog = tomllib.loads((DATA / "catalog.toml").read_text(encoding="utf-8"))
    skills = {}
    for cid, component in catalog["component"].items():
        if component["kind"] == "skill":
            text = (DATA / component["path"] / "SKILL.md").read_text(encoding="utf-8")
            skills[cid] = {"text": text, "path": DATA / component["path"],
                           "description": re.search(r"^description: (.+)$", text, re.M).group(1)}
    return catalog, skills


def words(text):
    # a crude stem is enough to match "links" with "link" and "processing" with "process"
    return [re.sub(r"(ing|ed|es|s)$", "", word) for word in re.findall(r"[a-z]+", text.lower()) if len(word) > 2]


class SkillEcosystemTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog, cls.skills = load()

    def test_everything_that_ships_is_in_the_catalog(self):
        """A skill folder that is not in the catalog is either forgotten or private: it must not be published."""
        folders = {path.parent.relative_to(DATA).as_posix() for path in DATA.rglob("SKILL.md")}
        listed = {component["path"] for component in self.catalog["component"].values() if component["kind"] == "skill"}
        self.assertEqual(folders, listed)

    def test_frontmatter_is_plain_yaml(self):
        for cid, skill in self.skills.items():
            with self.subTest(cid):
                front = skill["text"].split("---\n")[1].strip().split("\n")
                self.assertEqual([line.split(":")[0] for line in front], ["name", "description"])
                self.assertNotRegex(skill["description"], r": |\s#|:$", "a strict YAML parser rejects this unquoted text")
                self.assertNotRegex(skill["description"], r"^([\"'&*!|>%@`\[{]|[-?:] )")

    def test_descriptions_say_when_and_fit_the_listing(self):
        for cid, skill in self.skills.items():
            with self.subTest(cid):
                self.assertRegex(skill["description"], r"\b(Use|use) (for|when|before|on|after)\b")
                self.assertLessEqual(len(skill["description"]), 600)
        self.assertLessEqual(sum(len(cid) + len(s["description"]) for cid, s in self.skills.items()), LISTING_BUDGET)

    def test_references_exist(self):
        known = set(self.skills) | {"nexo-navigator", "nexo-city", "nexo-snippet"}
        for cid, skill in self.skills.items():
            for path in [skill["path"] / "SKILL.md", *skill["path"].glob("references/*.md")]:
                with self.subTest(path.relative_to(DATA).as_posix()):
                    text = path.read_text(encoding="utf-8")
                    for target in re.findall(r"\]\((?!https?:|#)([^)#]+)", text):
                        self.assertTrue((path.parent / target).is_file(), "broken link: " + target)
                    for target, anchor in re.findall(r"\]\((?!https?:)([^)#]*)#([^)]+)\)", text):
                        titles = re.findall(r"(?m)^#+ (.+)$", (path.parent / target if target else path).read_text(encoding="utf-8"))
                        slugs = {re.sub(r"[^\w\- ]", "", title.lower()).replace(" ", "-") for title in titles}
                        self.assertIn(anchor, slugs)
                    self.assertEqual(set(LISTED.findall(text)) - known, set(), "names something that is not in the catalog")
            for reference in skill["path"].glob("references/*.md"):
                self.assertIn("references/" + reference.name, skill["text"], "nothing in SKILL.md leads to this file")

    @unittest.skipUnless((REPO / "docs").is_dir(), "the documentation is not shipped in the sdist")
    def test_every_skill_is_documented(self):
        docs = (REPO / "docs" / "skills.md").read_text(encoding="utf-8")
        for cid in self.skills:
            self.assertRegex(docs, r"(?m)^### `{}`$".format(cid))
        self.assertEqual(set(re.findall(r"(?m)^### `(nexo-[a-z-]+)`$", docs)), set(self.skills))


class TriggerCasesTests(unittest.TestCase):
    """A cheap alarm. scripts/eval_skill_triggers.py is the real measurement, with a model."""

    @classmethod
    def setUpClass(cls):
        _, cls.skills = load()
        cls.spec = json.loads((REPO / "tests" / "fixtures" / "skill-triggers.json").read_text(encoding="utf-8"))

    def test_cases_name_real_skills_and_cover_every_one(self):
        known = set(self.skills) | set(self.spec["distractors"]) | {"none"}
        covered = Counter()
        for case in self.spec["cases"]:
            self.assertLessEqual(set(case["expect"]), known, case["ask"])
            covered.update(case["expect"][:1])
        for cid in self.skills:
            self.assertGreaterEqual(covered[cid], 2, "too few example requests for " + cid)

    def test_descriptions_do_not_shadow_each_other(self):
        """Two skills that describe themselves with the same words are picked at random."""
        bags = {cid: Counter(words(skill["description"])) for cid, skill in self.skills.items()}
        weight = {word: math.log(len(bags) / sum(word in bag for bag in bags.values())) + 0.1
                  for bag in bags.values() for word in bag}
        vectors = {cid: {word: count * weight[word] for word, count in bag.items()} for cid, bag in bags.items()}
        norm = {cid: math.sqrt(sum(v * v for v in vector.values())) for cid, vector in vectors.items()}
        for a in vectors:
            for b in vectors:
                if a < b:
                    dot = sum(value * vectors[b].get(word, 0) for word, value in vectors[a].items())
                    self.assertLess(dot / (norm[a] * norm[b]), 0.35, "{} and {} look alike".format(a, b))


if __name__ == "__main__":
    unittest.main()
