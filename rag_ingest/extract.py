"""Text extraction for TXT, DOCX and PDF.

Output is an ordered list of Blocks. Each block keeps its page number (PDF only)
and the section heading it belongs to. DOCX files have no fixed pages, so their
page is None. The PDF path needs PyMuPDF on your machine (pip install pymupdf).
"""
from __future__ import annotations

import re
import zipfile
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
SUPPORTED_EXTENSIONS = {".txt", ".docx", ".pdf"}

MODAL_WORDS = re.compile(r"\b(must|shall|may|should|never|always|do not|don't|cannot)\b", re.IGNORECASE)
NUMBERED_START = re.compile(r"^\s*(\d+(\.\d+)*[.)]?|[A-Z][.)])\s+\S")


class ExtractionError(Exception):
    """The file cannot be read or contains no usable text. The message is safe to show users."""


@dataclass
class Block:
    kind: str                  # "heading" | "paragraph" | "table_row"
    text: str
    page: int | None = None
    section: str = ""          # heading this block belongs to
    index: int = 0             # position in the document


@dataclass
class ExtractResult:
    blocks: list[Block]
    warnings: list[str] = field(default_factory=list)
    page_count: int | None = None


def looks_like_heading(line: str) -> bool:
    s = line.strip()
    if not s or len(s) > 90:
        return False
    if MODAL_WORDS.search(s):      # rule sentences are not headings, even when numbered
        return False
    if len(s.split()) > 8:
        return False
    if NUMBERED_START.match(s) and not s.endswith("."):
        return True
    return s.isupper() and any(c.isalpha() for c in s)


def _lines_to_blocks(lines: list[str], page: int | None) -> list[Block]:
    blocks: list[Block] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            blocks.append(Block("paragraph", " ".join(buf).strip(), page))
            buf.clear()

    for raw in lines:
        line = raw.strip()
        if not line:
            flush()
        elif looks_like_heading(line):
            flush()
            blocks.append(Block("heading", line, page))
        else:
            buf.append(line)
    flush()
    return blocks


def extract_txt(path: Path) -> ExtractResult:
    raw = path.read_bytes()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise ExtractionError("Text file is not UTF-8. Save it as UTF-8 so Tamil text is readable.")
    return ExtractResult(_lines_to_blocks(text.splitlines(), page=None))


def extract_docx(path: Path) -> ExtractResult:
    try:
        with zipfile.ZipFile(path) as z:
            if "word/document.xml" not in z.namelist():
                raise ExtractionError("Not a valid DOCX file.")
            root = ET.fromstring(z.read("word/document.xml"))
    except zipfile.BadZipFile:
        raise ExtractionError("Not a valid DOCX file.")
    except ET.ParseError:
        raise ExtractionError("DOCX content is corrupted.")

    body = root.find(W + "body")
    blocks: list[Block] = []
    if body is None:
        return ExtractResult(blocks)

    for child in body:
        if child.tag == W + "p":
            text = "".join(t.text or "" for t in child.iter(W + "t")).strip()
            if not text:
                continue
            style_el = child.find(f"{W}pPr/{W}pStyle")
            style = (style_el.get(W + "val") or "") if style_el is not None else ""
            is_heading = style.lower().startswith(("heading", "title"))
            blocks.append(Block("heading" if is_heading else "paragraph", text))
        elif child.tag == W + "tbl":
            for tr in child.iter(W + "tr"):
                cells = ["".join(t.text or "" for t in tc.iter(W + "t")).strip() for tc in tr.iter(W + "tc")]
                row = " | ".join(c for c in cells if c)
                if row:
                    blocks.append(Block("table_row", row))
    return ExtractResult(blocks)


def extract_pdf(path: Path) -> ExtractResult:
    try:
        import fitz  # PyMuPDF
    except ImportError:
        raise ExtractionError("PDF support needs PyMuPDF. Run: pip install pymupdf")

    blocks: list[Block] = []
    warnings: list[str] = []
    doc = fitz.open(str(path))
    for number, page in enumerate(doc, start=1):
        text = page.get_text("text")
        if not text.strip():
            warnings.append(f"page_{number}_no_text_needs_ocr")  # scanned page: reported, not silently dropped
            continue
        blocks.extend(_lines_to_blocks(text.splitlines(), page=number))
    page_count = len(doc)
    doc.close()
    warnings.append("pdf_tables_extracted_as_text_only")
    return ExtractResult(blocks, warnings, page_count)


def attach_sections(blocks: list[Block]) -> None:
    """Gives every block the heading it sits under. Headings belong to themselves."""
    current = "No section"
    for i, b in enumerate(blocks):
        b.index = i
        if b.kind == "heading":
            current = b.text
            b.section = b.text
        else:
            b.section = current


def extract_file(path: Path) -> ExtractResult:
    ext = path.suffix.lower()
    if ext == ".txt":
        return extract_txt(path)
    if ext == ".docx":
        return extract_docx(path)
    if ext == ".pdf":
        return extract_pdf(path)
    raise ExtractionError(f"'{ext}' is not supported. Use PDF, DOCX or TXT.")
