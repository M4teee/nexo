"""Tests for public Nexo skills, catalog skill entries, privacy rules, and extract.py."""
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import tomllib
import unittest
import zipfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DATA = REPO / "src" / "nexo" / "data"
CATALOG = DATA / "catalog.toml"
REVIEW = DATA / "skills" / "nexo-study" / "review.py"
EXTRACT = DATA / "skills" / "nexo-process-class" / "extract.py"

REQUIRED_SECTIONS = (
    "## When to use",
    "## Inputs",
    "## Workflow",
    "## Outputs",
    "## Safety",
    "## Limitations",
    "## Dependencies",
    "## Agents",
)

PUBLIC_SKILL_IDS = (
    "nexo-capture",
    "nexo-research",
    "nexo-audit",
    "nexo-resume",
    "nexo-close",
    "nexo-course",
    "nexo-process-class",
    "nexo-study",
    "nexo-discover",
    "nexo-degree",
    "nexo-calendar",
    "nexo-work",
    "nexo-task-contract",
    "nexo-review",
)

PRIVATE_PATTERNS = (
    ("spanish_materia", re.compile(r"\bmateria(s)?\b", re.I)),
    ("spanish_facultad", re.compile(r"\bfacultad\b", re.I)),
    ("spanish_catedra", re.compile(r"\bc[aá]tedra\b", re.I)),
    ("spanish_boveda", re.compile(r"\bb[oó]veda\b", re.I)),
    ("private_system_folder", re.compile(r"99-sistema", re.I)),
    ("private_hub", re.compile(r"\bHUB\b")),
    ("personal_path", re.compile(r"/Users/|/home/[A-Za-z0-9._-]+")),
    ("email", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")),
)


def parse_frontmatter(text):
    m = re.match(r"^---\r?\n(.*?)\r?\n---\r?\n", text, re.S)
    if not m:
        return {}
    out = {}
    for line in m.group(1).splitlines():
        lm = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", line)
        if lm:
            out[lm.group(1)] = lm.group(2).strip().strip("\"'")
    return out


def make_synthetic_pptx(dest):
    pres_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
        '<p:sldIdLst>'
        '<p:sldId id="256" r:id="rId1"/>'
        '<p:sldId id="257" r:id="rId2"/>'
        '</p:sldIdLst>'
        '</p:presentation>'
    )
    pres_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>'
        '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide2.xml"/>'
        '</Relationships>'
    )
    slide1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:sp><p:txBody>'
        '<a:p><a:r><a:t>Fourier Series</a:t></a:r></a:p>'
        '<a:p><a:r><a:t>Periodic signals decompose into harmonics.</a:t></a:r></a:p>'
        '</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    slide1_rels = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/notesSlide" Target="../notesSlides/notesSlide1.xml"/>'
        '</Relationships>'
    )
    notes1 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:notes xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:sp><p:txBody>'
        '<a:p><a:r><a:t>Emphasize orthogonality of sine and cosine.</a:t></a:r></a:p>'
        '<a:p><a:fld type="slidenum"><a:t>1</a:t></a:fld></a:p>'
        '</p:txBody></p:sp></p:spTree></p:cSld></p:notes>'
    )
    slide2 = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
        'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
        '<p:cSld><p:spTree><p:sp><p:txBody>'
        '<a:p><a:r><a:t>Sampling Theorem</a:t></a:r></a:p>'
        '<a:p><a:r><a:t>Sample above twice the highest frequency.</a:t></a:r></a:p>'
        '</p:txBody></p:sp></p:spTree></p:cSld></p:sld>'
    )
    with zipfile.ZipFile(dest, "w") as zf:
        zf.writestr("ppt/presentation.xml", pres_xml)
        zf.writestr("ppt/_rels/presentation.xml.rels", pres_rels)
        zf.writestr("ppt/slides/slide1.xml", slide1)
        zf.writestr("ppt/slides/_rels/slide1.xml.rels", slide1_rels)
        zf.writestr("ppt/notesSlides/notesSlide1.xml", notes1)
        zf.writestr("ppt/slides/slide2.xml", slide2)


def make_synthetic_docx(dest):
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Unit 1: Signals</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>A signal maps time to a measured quantity.</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="Heading2"/></w:pPr><w:r><w:t>Energy and Power</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>Finite energy implies zero average power.</w:t></w:r></w:p>'
        '</w:body></w:document>'
    )
    with zipfile.ZipFile(dest, "w") as zf:
        zf.writestr("word/document.xml", doc_xml)


class CatalogSkillTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = tomllib.loads(CATALOG.read_text(encoding="utf-8"))
        cls.skill_components = {
            cid: spec
            for cid, spec in cls.catalog["component"].items()
            if spec.get("kind") == "skill"
        }

    def test_every_catalog_skill_has_valid_skill_md(self):
        self.assertTrue(self.skill_components)
        for cid, spec in self.skill_components.items():
            skill_md = DATA / spec["path"] / "SKILL.md"
            self.assertTrue(skill_md.is_file(), f"missing SKILL.md for {cid}: {skill_md}")
            text = skill_md.read_text(encoding="utf-8")
            fm = parse_frontmatter(text)
            self.assertEqual(fm.get("name"), cid, f"frontmatter name mismatch in {skill_md}")
            self.assertTrue(fm.get("description"), f"empty description in {skill_md}")
            self.assertLessEqual(len(fm["description"]), 1024, f"description over the skill format's limit in {skill_md}")

    def test_public_skills_have_all_required_sections(self):
        for sid in PUBLIC_SKILL_IDS:
            self.assertIn(sid, self.skill_components)
            skill_md = DATA / self.skill_components[sid]["path"] / "SKILL.md"
            text = skill_md.read_text(encoding="utf-8")
            for heading in REQUIRED_SECTIONS:
                self.assertIn(heading, text, f"{sid}/SKILL.md missing section {heading}")
            self.assertLessEqual(len(text.splitlines()), 130, f"{sid}/SKILL.md is too long")

    def test_no_skill_contains_private_markers(self):
        for cid, spec in self.skill_components.items():
            skill_dir = DATA / spec["path"]
            for path in sorted(skill_dir.rglob("*")):
                if not path.is_file():
                    continue
                text = path.read_text(encoding="utf-8", errors="ignore")
                for label, pattern in PRIVATE_PATTERNS:
                    self.assertIsNone(
                        pattern.search(text),
                        f"{cid} ({path.name}) matched private marker {label}",
                    )


class ExtractToolTests(unittest.TestCase):
    def test_extract_pptx_slides_notes_pages_and_out(self):
        with tempfile.TemporaryDirectory() as tmp:
            pptx = Path(tmp) / "lecture1.pptx"
            make_synthetic_pptx(pptx)
            before = hashlib.sha256(pptx.read_bytes()).hexdigest()

            proc = subprocess.run([sys.executable, str(EXTRACT), str(pptx)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("## Slide 1", proc.stdout)
            self.assertIn("Fourier Series", proc.stdout)
            self.assertIn("### Notes", proc.stdout)
            self.assertIn("Emphasize orthogonality", proc.stdout)
            self.assertIn("## Slide 2", proc.stdout)
            self.assertIn("Sampling Theorem", proc.stdout)

            # --pages and --out
            out_dir = Path(tmp) / "out"
            proc2 = subprocess.run(
                [sys.executable, str(EXTRACT), str(pptx), "--pages", "2-2", "--out", str(out_dir)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc2.returncode, 0, proc2.stderr)
            written = out_dir / "lecture1.md"
            self.assertTrue(written.is_file())
            content = written.read_text(encoding="utf-8")
            self.assertNotIn("## Slide 1", content)
            self.assertIn("## Slide 2", content)
            self.assertIn("Sampling Theorem", content)

            # the same extraction again is fine; a file with other content is never replaced
            again = [sys.executable, str(EXTRACT), str(pptx), "--pages", "2-2", "--out", str(out_dir)]
            self.assertEqual(subprocess.run(again, capture_output=True).returncode, 0)
            written.write_text("my notes\n", encoding="utf-8")
            refused = subprocess.run(again, capture_output=True, text=True)
            self.assertNotEqual(refused.returncode, 0)
            self.assertIn("already exists", refused.stderr)
            self.assertEqual(written.read_text(encoding="utf-8"), "my notes\n")

            # input file never modified
            self.assertEqual(hashlib.sha256(pptx.read_bytes()).hexdigest(), before)

    def test_a_decompression_bomb_is_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            bomb = Path(tmp) / "bomb.docx"
            with zipfile.ZipFile(bomb, "w", zipfile.ZIP_DEFLATED) as archive:
                archive.writestr("word/document.xml", b" " * (65 * 2**20))
            proc = subprocess.run([sys.executable, str(EXTRACT), str(bomb)], capture_output=True, text=True)
            self.assertNotEqual(proc.returncode, 0)
            self.assertIn("larger than", proc.stderr)

    def test_extract_docx_headings_and_paragraphs(self):
        with tempfile.TemporaryDirectory() as tmp:
            docx = Path(tmp) / "handout.docx"
            make_synthetic_docx(docx)
            proc = subprocess.run([sys.executable, str(EXTRACT), str(docx)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("# Unit 1: Signals", proc.stdout)
            self.assertIn("A signal maps time to a measured quantity.", proc.stdout)
            self.assertIn("## Energy and Power", proc.stdout)
            self.assertIn("Finite energy implies zero average power.", proc.stdout)

    def test_extract_txt_passthrough(self):
        with tempfile.TemporaryDirectory() as tmp:
            txt = Path(tmp) / "notes.txt"
            txt.write_text("Hello signals\n", encoding="utf-8")
            proc = subprocess.run([sys.executable, str(EXTRACT), str(txt)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertEqual(proc.stdout, "Hello signals\n")

    def test_extract_transcript_blocks_speakers_and_rolling_captions(self):
        vtt = ("WEBVTT\n\nNOTE made by a tool\n00:00.000 --> 00:01.000\nold cue\n\n00:01.000 --> 00:04.000\n<v Lecturer>A graph is <c.key>bipartite</c>\n\n"
               "00:04.000 --> 00:06.000\nLecturer: A graph is bipartite\nif it has no odd cycles.\n\n"
               "01:05:00.500 --> 01:05:04.000\nThat &amp; the proof\n")
        srt = "1\r\n00:00:01,000 --> 00:00:03,000\r\nFirst idea\r\n\r\n2\r\n00:05:01,000 --> 00:05:03,000\r\nSecond idea\r\n"
        with tempfile.TemporaryDirectory() as tmp:
            for name, text in (("a.vtt", vtt), ("b.srt", srt), ("empty.srt", "no captions here\n")):
                (Path(tmp) / name).write_bytes(text.encode("utf-8"))
            run = lambda *args: subprocess.run([sys.executable, str(EXTRACT), *args], capture_output=True, text=True)
            first = run(str(Path(tmp) / "a.vtt"))
            self.assertEqual(first.returncode, 0, first.stderr)
            out = first.stdout
            self.assertIn("## Block 1 (00:00:00-00:05:00)\n\nLecturer: A graph is bipartite if it has no odd cycles.\n", out)
            self.assertIn("## Block 14 (01:05:00-01:10:00)\n\nThat & the proof\n", out)
            self.assertNotIn("made by a tool", out)
            self.assertNotIn("old cue", out)
            second = run(str(Path(tmp) / "b.srt"), "--pages", "2").stdout
            self.assertEqual(second, "## Block 2 (00:05:00-00:10:00)\n\nSecond idea\n")
            self.assertEqual(run(str(Path(tmp) / "empty.srt")).returncode, 2)
            self.assertNotIn("## Block 2 ", out, "a block where nobody speaks is left out")
            self.assertEqual(run(str(Path(tmp) / "b.srt"), "--pages", "9").returncode, 2)

    def test_repeated_speech_after_a_pause_is_kept(self):
        srt = "1\n00:00:01,000 --> 00:00:02,000\nYes\n\n2\n00:00:04,000 --> 00:00:05,000\nYes\n\n3\n00:00:05,000 --> 00:00:06,000\nYes\nit is\n"
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "a.srt").write_text(srt, encoding="utf-8")
            proc = subprocess.run([sys.executable, str(EXTRACT), str(Path(tmp) / "a.srt")], capture_output=True, text=True)
        self.assertTrue(proc.stdout.endswith("\n\nYes Yes it is\n"), proc.stdout)

    def test_only_caption_markup_is_removed(self):
        said = "If x<5 and y>2, or u<v and v>w, vector<int> <i>works</i> <00:00:01.500><c>here</c>"
        with tempfile.TemporaryDirectory() as tmp:
            srt = Path(tmp) / "a.srt"
            srt.write_text("1\n00:00:01,000 --> 00:00:02,000\n" + said + "\n", encoding="utf-8")
            proc = subprocess.run([sys.executable, str(EXTRACT), str(srt)], capture_output=True, text=True)
            self.assertIn("\n\nIf x<5 and y>2, or u<v and v>w, vector<int> works here\n", proc.stdout)
            srt.write_text("1\n00:00:01,000 --> 00:00:02,000\n<i> </i>\n", encoding="utf-8")
            proc = subprocess.run([sys.executable, str(EXTRACT), str(srt)], capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2)

    def test_missing_file_and_bad_pages_exit_2(self):
        proc = subprocess.run(
            [sys.executable, str(EXTRACT), "/nonexistent/nexo-slide.pptx"],
            capture_output=True,
            text=True,
        )
        self.assertEqual(proc.returncode, 2)

        with tempfile.TemporaryDirectory() as tmp:
            txt = Path(tmp) / "a.txt"
            txt.write_text("ok", encoding="utf-8")
            bad_range = subprocess.run(
                [sys.executable, str(EXTRACT), str(txt), "--pages", "5-2"],
                capture_output=True,
                text=True,
            )
            self.assertEqual(bad_range.returncode, 2)

    def test_pdf_without_pdftotext_exits_3_and_names_poppler(self):
        with tempfile.TemporaryDirectory() as tmp:
            pdf = Path(tmp) / "slides.pdf"
            pdf.write_bytes(b"%PDF-1.4\n")
            env = {k: v for k, v in os.environ.items() if k != "PATH"}
            env["PATH"] = ""
            proc = subprocess.run(
                [sys.executable, str(EXTRACT), str(pdf)],
                capture_output=True,
                text=True,
                env=env,
            )
            self.assertEqual(proc.returncode, 3, proc.stdout + proc.stderr)
            self.assertIn("poppler", proc.stderr.lower())


class ReviewToolTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.note = Path(tmp.name) / "Review questions.md"

    def run_tool(self, command, *args, today="2026-03-01", code=0):
        proc = subprocess.run([sys.executable, str(REVIEW), command, str(self.note), *args, "--today", today],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, code, proc.stderr)
        return json.loads(proc.stdout) if code == 0 else proc.stderr

    def add(self, question="What is a monoid?", **options):
        extra = [part for key, value in options.items() for part in ("--" + key, value)]
        return self.run_tool("add", "--question", question, "--answer", "A set with an associative operation", *extra)

    def test_answers_are_withheld_and_misses_come_first(self):
        self.add()
        self.add("Why does it need an identity?", mistake="forgot the identity", topic="Algebra")
        self.assertEqual(self.run_tool("due")["due"], 0)
        listed = self.run_tool("due", today="2026-03-02")
        self.assertEqual([q["id"] for q in listed["questions"]], ["Q2", "Q1"])
        self.assertNotIn("answer", listed["questions"][0])
        self.assertIn("answer", self.run_tool("due", "--answers", today="2026-03-02")["questions"][0])
        self.assertEqual(self.run_tool("due", "--topic", "algebra", today="2026-03-02")["due"], 1)
        self.assertEqual(self.run_tool("stats", today="2026-03-02")["topics"]["Algebra"], {"questions": 1, "due": 1, "misses": 1})

    def test_spacing_grows_resets_and_respects_the_exam(self):
        self.add()
        self.assertEqual(self.run_tool("answer", "Q1", "right", today="2026-03-02")["due"], "2026-03-04")
        self.assertEqual(self.run_tool("answer", "1", "right", today="2026-03-04")["due"], "2026-03-09")
        partial = self.run_tool("answer", "Q1", "partial", today="2026-03-09")
        self.assertEqual((partial["due"], partial["streak"]), ("2026-03-11", 2))
        self.assertEqual(self.run_tool("answer", "Q1", "right", "--exam", "2026-03-15", today="2026-03-11")["due"], "2026-03-14")
        wrong = self.run_tool("answer", "Q1", "wrong", "--mistake", "mixed it up with a group", today="2026-03-14")
        self.assertEqual((wrong["due"], wrong["streak"], wrong["misses"]), ("2026-03-15", 0, 1))
        self.assertIn("- mistake: mixed it up with a group", self.note.read_text(encoding="utf-8"))

    def test_text_the_student_wrote_is_kept(self):
        self.add()
        text = self.note.read_text(encoding="utf-8").replace("- streak: 0\n", "") + "\nMy own remark.\n\n## Other section\n- due: soon\n"
        self.note.write_text(text, encoding="utf-8")
        self.run_tool("answer", "Q1", "right", today="2026-03-02")
        after = self.note.read_text(encoding="utf-8")
        self.assertIn("My own remark.\n\n## Other section\n- due: soon\n", after)
        self.assertIn("- streak: 1\n", after)

    def test_line_ends_are_kept(self):
        self.add()
        self.note.write_bytes(self.note.read_bytes().replace(b"\n", b"\r\n"))
        self.run_tool("answer", "Q1", "right", today="2026-03-02")
        self.add("Another one?")
        data = self.note.read_bytes()
        self.assertEqual(data.count(b"\n"), data.count(b"\r\n"))

    def test_tags_and_code_inside_a_question_do_not_end_it(self):
        self.add()
        extra = "- due: 2026-03-02\n#algebra\n```python\n# a comment\n## Q1 · not a question\n- streak: 9\n```\n- streak: 4\n- misses: 2"
        text = self.note.read_text(encoding="utf-8").replace("- streak: 0\n- misses: 0\n", "").replace("- due: 2026-03-02", extra)
        self.note.write_text(text, encoding="utf-8")
        result = self.run_tool("answer", "Q1", "right", today="2026-03-02")
        self.assertEqual((result["streak"], result["misses"]), (5, 2))
        self.assertEqual(self.note.read_text(encoding="utf-8"),
                         text.replace("- streak: 4", "- streak: 5").replace("- due: 2026-03-02", "- due: 2026-04-01"))

    def test_hand_edited_notes_that_cannot_be_scheduled_are_refused(self):
        self.add()
        good = self.note.read_text(encoding="utf-8")
        for bad in (good.replace("- streak: 0", "- streak: -1"), good.replace("- misses: 0", "- misses: -2"), good + "\n```\nopen\n"):
            self.note.write_text(bad, encoding="utf-8")
            self.run_tool("answer", "Q1", "right", code=2)
            self.assertEqual(self.note.read_text(encoding="utf-8"), bad)

    def test_small_inputs(self):
        self.note = self.note.parent / "Exams" / self.note.name
        self.add(mistake="  ")
        self.assertIn("- misses: 0", self.note.read_text(encoding="utf-8"))
        self.run_tool("due", "--limit", "0", code=2)
        self.note.write_text("\ufeff## Q1 · First line\n- due: 2026-03-01\n", encoding="utf-8")
        self.assertEqual(self.run_tool("stats")["questions"], 1)

    def test_errors_leave_the_note_untouched(self):
        self.run_tool("due", code=2)
        self.add()
        self.assertIn("already asks", self.run_tool("add", "--question", "what is a MONOID?", "--answer", "x", code=2))
        self.run_tool("answer", "Q9", "right", code=2)
        broken = self.note.read_text(encoding="utf-8").replace("- due: 2026-03-02", "- due: tomorrow")
        self.note.write_text(broken, encoding="utf-8")
        self.assertIn("Q1", self.run_tool("answer", "Q1", "right", code=2))
        self.assertEqual(self.note.read_text(encoding="utf-8"), broken)


if __name__ == "__main__":
    unittest.main()
