"""Read-only text extractor for class material (PPTX, DOCX, PDF, TXT/MD) and lecture transcripts (SRT, VTT).

Usage:
    python3 extract.py <file> [--pages A-B] [--out DIR]

Standard library only (Python 3.9+). Never modifies the input file.
Exit codes: 0 ok, 2 bad input, 3 missing optional program (pdftotext / poppler).
"""

import argparse
import html
import posixpath
import re
import shutil
import subprocess
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

MAX_PART_BYTES = 64 * 2**20
EXIT_OK = 0
EXIT_BAD_INPUT = 2
EXIT_MISSING_PROGRAM = 3

A_NS = "http://schemas.openxmlformats.org/drawingml/2006/main"
P_NS = "http://schemas.openxmlformats.org/presentationml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"


class ExtractError(Exception):
    def __init__(self, message, exit_code=EXIT_BAD_INPUT):
        super().__init__(message)
        self.exit_code = exit_code


def parse_pages(spec):
    """Parse 'A-B' or 'N' (1-indexed, inclusive) into (start, end)."""
    if spec is None:
        return None
    m = re.fullmatch(r"\s*(\d+)(?:\s*-\s*(\d+))?\s*", spec)
    if not m:
        raise ExtractError(f"invalid --pages value {spec!r}; expected N or A-B (e.g. 1-10)")
    start = int(m.group(1))
    end = int(m.group(2)) if m.group(2) is not None else start
    if start < 1 or end < start:
        raise ExtractError(f"invalid page range {spec!r}: start must be >= 1 and <= end")
    return (start, end)


def _extract_a_paragraphs(root, skip_slidenum=False):
    """Extract DrawingML paragraphs (<a:p>) from a slide or notes XML tree."""
    lines = []
    for p in root.iter(f"{{{A_NS}}}p"):
        parts = []
        for elem in p:
            tag = elem.tag
            if tag == f"{{{A_NS}}}r":
                t = elem.find(f"{{{A_NS}}}t")
                if t is not None and t.text:
                    parts.append(t.text)
            elif tag == f"{{{A_NS}}}fld":
                if skip_slidenum and elem.attrib.get("type") == "slidenum":
                    continue
                t = elem.find(f"{{{A_NS}}}t")
                if t is not None and t.text:
                    parts.append(t.text)
            elif tag == f"{{{A_NS}}}br":
                parts.append("\n")
            elif tag == f"{{{A_NS}}}t" and elem.text:
                parts.append(elem.text)
        text = "".join(parts).strip()
        if text:
            lines.append(text)
    return lines


def _pptx_slide_paths(zf):
    """Return slide XML paths in presentation order."""
    names = set(zf.namelist())
    pres_path = "ppt/presentation.xml"
    rels_path = "ppt/_rels/presentation.xml.rels"
    if pres_path in names and rels_path in names:
        try:
            rels_root = ET.fromstring(_read_part(zf, rels_path))
            rid_to_target = {}
            for rel in rels_root:
                rid = rel.attrib.get("Id")
                target = rel.attrib.get("Target")
                if rid and target:
                    resolved = posixpath.normpath(posixpath.join("ppt", target)).lstrip("/")
                    rid_to_target[rid] = resolved
            pres_root = ET.fromstring(_read_part(zf, pres_path))
            ordered = []
            for sld in pres_root.iter(f"{{{P_NS}}}sldId"):
                rid = sld.attrib.get(f"{{{R_NS}}}id")
                target = rid_to_target.get(rid)
                if target and target in names:
                    ordered.append(target)
            if ordered:
                return ordered
        except ET.ParseError:
            pass
    slides = [n for n in names if re.fullmatch(r"ppt/slides/slide\d+\.xml", n)]
    slides.sort(key=lambda n: int(re.search(r"slide(\d+)\.xml$", n).group(1)))
    return slides


def _pptx_notes_path(zf, slide_path, names):
    """Find the notesSlide XML linked to slide_path, if any."""
    slide_dir, slide_name = posixpath.split(slide_path)
    rels_path = posixpath.join(slide_dir, "_rels", slide_name + ".rels")
    if rels_path in names:
        try:
            rels_root = ET.fromstring(_read_part(zf, rels_path))
            for rel in rels_root:
                rtype = rel.attrib.get("Type", "")
                target = rel.attrib.get("Target", "")
                if "notesSlide" in rtype and target:
                    resolved = posixpath.normpath(posixpath.join(slide_dir, target)).lstrip("/")
                    if resolved in names:
                        return resolved
        except ET.ParseError:
            pass
    m = re.search(r"slide(\d+)\.xml$", slide_path)
    if m:
        fallback = f"ppt/notesSlides/notesSlide{m.group(1)}.xml"
        if fallback in names:
            return fallback
    return None


def _read_part(zf, name):
    """One file of an Office document, refusing the sizes only a decompression bomb has."""
    if zf.getinfo(name).file_size > MAX_PART_BYTES:
        raise ExtractError(f"{name} is larger than {MAX_PART_BYTES // 2**20} MB uncompressed; the file is damaged or unsafe")
    return zf.read(name)


def extract_pptx(path, pages):
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExtractError(f"cannot open PPTX {path}: {exc}") from exc
    with zf:
        names = set(zf.namelist())
        slides = _pptx_slide_paths(zf)
        if not slides:
            raise ExtractError(f"no slides found in PPTX: {path}")
        blocks = []
        for idx, slide_path in enumerate(slides, start=1):
            if pages and not (pages[0] <= idx <= pages[1]):
                continue
            try:
                slide_root = ET.fromstring(_read_part(zf, slide_path))
            except ET.ParseError as exc:
                raise ExtractError(f"invalid XML in {slide_path}: {exc}") from exc
            lines = _extract_a_paragraphs(slide_root)
            section = [f"## Slide {idx}"]
            if lines:
                section.append("\n\n".join(lines))
            notes_path = _pptx_notes_path(zf, slide_path, names)
            if notes_path:
                try:
                    notes_root = ET.fromstring(_read_part(zf, notes_path))
                except ET.ParseError:
                    notes_root = None
                if notes_root is not None:
                    notes_lines = _extract_a_paragraphs(notes_root, skip_slidenum=True)
                    if notes_lines:
                        section.append("### Notes\n\n" + "\n\n".join(notes_lines))
            blocks.append("\n\n".join(section))
    return ("\n\n".join(blocks).rstrip() + "\n") if blocks else ""


def _docx_heading_level(p):
    ppr = p.find(f"{{{W_NS}}}pPr")
    if ppr is None:
        return 0
    style = ppr.find(f"{{{W_NS}}}pStyle")
    if style is None:
        return 0
    val = style.attrib.get(f"{{{W_NS}}}val", "").strip()
    low = val.lower()
    if low == "title":
        return 1
    m = re.fullmatch(r"heading\s*([1-6])", low)
    return int(m.group(1)) if m else 0


def _docx_paragraph_text(p):
    parts = []
    for elem in p.iter():
        if elem.tag == f"{{{W_NS}}}t" and elem.text:
            parts.append(elem.text)
        elif elem.tag == f"{{{W_NS}}}tab":
            parts.append("\t")
        elif elem.tag in (f"{{{W_NS}}}br", f"{{{W_NS}}}cr"):
            parts.append("\n")
    return "".join(parts).strip()


def extract_docx(path):
    try:
        zf = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError) as exc:
        raise ExtractError(f"cannot open DOCX {path}: {exc}") from exc
    with zf:
        if "word/document.xml" not in zf.namelist():
            raise ExtractError(f"missing word/document.xml in DOCX: {path}")
        try:
            root = ET.fromstring(_read_part(zf, "word/document.xml"))
        except ET.ParseError as exc:
            raise ExtractError(f"invalid XML in word/document.xml: {exc}") from exc
    body = root.find(f"{{{W_NS}}}body")
    if body is None:
        return ""
    blocks = []
    for child in body:
        if child.tag == f"{{{W_NS}}}p":
            text = _docx_paragraph_text(child)
            if not text:
                continue
            level = _docx_heading_level(child)
            blocks.append(f"{'#' * level} {text}" if level else text)
        elif child.tag == f"{{{W_NS}}}tbl":
            rows = []
            for tr in child.findall(f"{{{W_NS}}}tr"):
                cells = []
                for tc in tr.findall(f"{{{W_NS}}}tc"):
                    cell_text = " ".join(
                        t for t in (_docx_paragraph_text(p) for p in tc.findall(f"{{{W_NS}}}p")) if t
                    )
                    cells.append(cell_text.replace("|", "\\|"))
                if cells:
                    rows.append("| " + " | ".join(cells) + " |")
            if rows:
                cols = rows[0].count("|") - 1
                if len(rows) >= 2:
                    sep = "| " + " | ".join("---" for _ in range(max(1, cols))) + " |"
                    blocks.append("\n".join([rows[0], sep] + rows[1:]))
                else:
                    blocks.append("\n".join(rows))
    return ("\n\n".join(blocks).rstrip() + "\n") if blocks else ""


def extract_pdf(path, pages):
    pdftotext = shutil.which("pdftotext")
    if not pdftotext:
        raise ExtractError(
            "pdftotext not found on PATH. Install poppler to extract PDFs "
            "(macOS: `brew install poppler`; Debian/Ubuntu: `sudo apt install poppler-utils`; "
            "Windows: `winget install oschwartz10612.Poppler`).",
            exit_code=EXIT_MISSING_PROGRAM,
        )
    cmd = [pdftotext, "-layout", "-enc", "UTF-8", "-eol", "unix"]
    if pages:
        cmd.extend(["-f", str(pages[0]), "-l", str(pages[1])])
    cmd.extend([str(Path(path).absolute()), "-"])  # absolute: a name may start with "-"
    proc = subprocess.run(cmd, capture_output=True, encoding="utf-8", errors="replace")
    if proc.returncode != 0:
        detail = (proc.stderr or proc.stdout or "pdftotext failed").strip()
        raise ExtractError(f"pdftotext failed on {path}: {detail}")
    raw_pages = proc.stdout.split("\x0c")
    if raw_pages and not raw_pages[-1].strip():
        raw_pages.pop()
    start = pages[0] if pages else 1
    blocks = []
    for offset, page_text in enumerate(raw_pages):
        body = page_text.strip()
        blocks.append(f"## Page {start + offset}\n\n{body}" if body else f"## Page {start + offset}")
    return ("\n\n".join(blocks).rstrip() + "\n") if blocks else ""


CLOCK = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
TIMING = re.compile(r"^\s*" + CLOCK + r"\s*-->\s*" + CLOCK)
BLOCK_SECONDS = 300
# only caption markup: "x<5 and y>2" or "vector<int>" is what the lecturer wrote
MARKUP = re.compile(r"</?(?:b|i|u|s|c|ruby|rt)(?:\.[^\s>]*)?>|</?font(?:\s[^>]*)?>|<[\d:]+[.,]\d{1,3}>", re.IGNORECASE)
VTT_VOICE = re.compile(r"<v(?:\.[^\s>]*)?\s([^>]+)>")
VTT_MARKUP = re.compile(r"</v>|</?lang(?:\s[^>]*)?>")


def _seconds(hours, minutes, seconds, fraction):
    return int(hours or 0) * 3600 + int(minutes) * 60 + int(seconds) + float("0." + fraction)


def _clock(seconds):
    return "{:02d}:{:02d}:{:02d}".format(seconds // 3600, seconds % 3600 // 60, seconds % 60)


def extract_transcript(path, pages):
    """Subtitles grouped in five-minute blocks; the text that rolling captions repeat is kept once."""
    try:
        text = path.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        raise ExtractError(f"cannot read {path}: {exc}") from exc
    blocks, previous, ended = {}, [], None
    for cue in re.split(r"\n\s*\n", text.replace("\r\n", "\n").replace("\r", "\n")):
        lines = cue.split("\n")
        at = next((i for i, line in enumerate(lines) if TIMING.match(line)), None)
        if at is None or re.match(r"\s*(NOTE|STYLE|REGION)(\s|$)", cue):  # file header, style or comment
            continue
        times = TIMING.match(lines[at]).groups()
        start, end = _seconds(*times[:4]), _seconds(*times[4:])
        spoken = []
        for line in lines[at + 1:]:
            if path.suffix.lower() == ".vtt":
                line = VTT_MARKUP.sub("", VTT_VOICE.sub(r"\1: ", line))
            line = html.unescape(MARKUP.sub("", line))
            line = " ".join(line.split())
            if line:
                spoken.append(line)
        if not spoken:
            continue
        # a rolling caption repeats the last lines of the one before it, without a pause; after a pause it was said twice
        rolling = ended is not None and start <= ended + 0.1
        overlap = next((n for n in range(min(len(previous), len(spoken)), 0, -1) if previous[-n:] == spoken[:n]), 0) if rolling else 0
        if spoken[overlap:]:
            blocks.setdefault(int(start // BLOCK_SECONDS), []).extend(spoken[overlap:])
        previous, ended = spoken, end
    if not blocks:
        raise ExtractError(f"no timed captions found in {path}")
    parts = []
    for index, spoken in sorted(blocks.items()):
        if pages and not (pages[0] <= index + 1 <= pages[1]):
            continue
        times = f"{_clock(index * BLOCK_SECONDS)}-{_clock((index + 1) * BLOCK_SECONDS)}"
        parts.append(f"## Block {index + 1} ({times})\n\n" + " ".join(spoken))
    if not parts:
        raise ExtractError(f"nobody speaks in those blocks; {path.name} ends in block {max(blocks) + 1}")
    return "\n\n".join(parts) + "\n"


def extract_text(path):
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as exc:
        raise ExtractError(f"cannot read {path}: {exc}") from exc
    return text if text.endswith("\n") or not text else text + "\n"


def extract_file(path, pages=None):
    path = Path(path)
    if not path.exists():
        raise ExtractError(f"file does not exist: {path}")
    if not path.is_file():
        raise ExtractError(f"not a regular file: {path}")
    ext = path.suffix.lower()
    if ext == ".pptx":
        return extract_pptx(path, pages)
    if ext == ".docx":
        return extract_docx(path)
    if ext == ".pdf":
        return extract_pdf(path, pages)
    if ext in (".txt", ".md", ".markdown"):
        return extract_text(path)
    if ext in (".srt", ".vtt"):
        return extract_transcript(path, pages)
    raise ExtractError(f"unsupported file format {ext or '(none)'}; supported: .pptx, .docx, .pdf, .srt, .vtt, .txt, .md "
                       "(transcribe audio and video first)")


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="extract.py",
        description="Extract class material (PPTX, DOCX, PDF, SRT, VTT, TXT, MD) to Markdown without modifying the input.",
    )
    parser.add_argument("file", help="path to the source file")
    parser.add_argument("--pages", help="1-indexed page/slide range A-B or single page N (PPTX, PDF; five-minute blocks in SRT, VTT)")
    parser.add_argument("--out", help="output directory; writes <DIR>/<stem>.md instead of stdout")
    args = parser.parse_args(argv)
    if sys.platform == "win32" and hasattr(sys.stdout, "reconfigure"):  # its default there is not UTF-8
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        pages = parse_pages(args.pages)
        markdown = extract_file(args.file, pages=pages)
        if args.out:
            out_dir = Path(args.out)
            out_dir.mkdir(parents=True, exist_ok=True)
            out_file = out_dir / (Path(args.file).stem + ".md")
            try:
                with out_file.open("x", encoding="utf-8", newline="\n") as handle:
                    handle.write(markdown)
            except FileExistsError:
                if out_file.read_text(encoding="utf-8") != markdown:
                    raise ExtractError(f"{out_file} already exists with other content; it may be someone's notes. Choose "
                                       "another --out") from None
            print(str(out_file))
        else:
            sys.stdout.write(markdown)
        return EXIT_OK
    except ExtractError as exc:
        print(f"extract.py: {exc}", file=sys.stderr)
        return exc.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
