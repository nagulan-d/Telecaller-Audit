"""Phase 2 ingestion tests: extraction, rule labels, chunking and metadata.

DOCX and TXT files are built inside the tests. The PDF test runs only when PyMuPDF is installed.
"""
import shutil
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from rag_ingest.chunking import MAX_CHARS, pack_sentences  # noqa: E402
from rag_ingest.extract import ExtractionError, extract_file, looks_like_heading  # noqa: E402
from rag_ingest.pipeline import IngestError, ingest_document  # noqa: E402
from rag_ingest.rules import classify  # noqa: E402

W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def make_docx(path: Path, items: list) -> None:
    """items: ("Heading1", text) | (None, text) | ("table", [[cell, ...], ...])"""
    body = ""
    for style, content in items:
        if style == "table":
            rows = "".join(
                "<w:tr>" + "".join(f"<w:tc><w:p><w:r><w:t>{escape(c)}</w:t></w:r></w:p></w:tc>" for c in row) + "</w:tr>"
                for row in content
            )
            body += f"<w:tbl>{rows}</w:tbl>"
        else:
            ppr = f'<w:pPr><w:pStyle w:val="{style}"/></w:pPr>' if style else ""
            body += f"<w:p>{ppr}<w:r><w:t>{escape(content)}</w:t></w:r></w:p>"
    xml = f'<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document {W_NS}><w:body>{body}</w:body></w:document>'
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("word/document.xml", xml)


class ExtractionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_docx_headings_paragraphs_and_tables(self):
        path = self.tmp / "policy.docx"
        make_docx(path, [
            ("Heading1", "4. Opening Procedure"),
            (None, "Agent must greet the customer by name."),
            ("table", [["Plan", "Price"], ["PRO-450", "Rs 450"]]),
        ])
        res = extract_file(path)
        kinds = [b.kind for b in res.blocks]
        self.assertEqual(kinds, ["heading", "paragraph", "table_row", "table_row"])
        self.assertEqual(res.blocks[2].text, "Plan | Price")
        self.assertIsNone(res.blocks[1].page)  # DOCX has no fixed pages

    def test_txt_numbered_heading_and_rule(self):
        path = self.tmp / "script.txt"
        path.write_text("4.2 Mandatory disclosure\n\nAgent must state the cancellation fee of Rs 500.\n", encoding="utf-8")
        res = extract_file(path)
        self.assertEqual(res.blocks[0].kind, "heading")
        self.assertEqual(res.blocks[1].kind, "paragraph")

    def test_txt_must_be_utf8(self):
        path = self.tmp / "bad.txt"
        path.write_bytes("வணக்கம்".encode("utf-16"))
        with self.assertRaises(ExtractionError):
            extract_file(path)

    def test_numbered_rule_is_not_a_heading(self):
        self.assertFalse(looks_like_heading("1. Always greet the customer"))
        self.assertTrue(looks_like_heading("4.2 Mandatory disclosure"))

    def test_empty_docx_rejected_by_pipeline(self):
        path = self.tmp / "empty.docx"
        make_docx(path, [])
        with self.assertRaises(IngestError):
            ingest_document(path, "C1", "D1", "Empty", "1.0")

    def test_unsupported_extension_rejected(self):
        path = self.tmp / "sheet.xlsx"
        path.write_bytes(b"x")
        with self.assertRaises(IngestError):
            ingest_document(path, "C1", "D1", "Sheet", "1.0")


class RuleClassificationTests(unittest.TestCase):
    def test_mandatory(self):
        self.assertEqual(classify("Agent must state the cancellation fee."), "mandatory")

    def test_prohibited_beats_mandatory(self):
        self.assertEqual(classify("Agent must not promise a refund."), "prohibited")

    def test_optional(self):
        self.assertEqual(classify("Agent may mention the warranty."), "optional")

    def test_information(self):
        self.assertEqual(classify("PRO-450 includes 50 GB of storage."), "information")

    def test_tamil_markers(self):
        self.assertEqual(classify("வாடிக்கையாளர் பெயரை கேட்பது கட்டாயம்."), "mandatory")
        self.assertEqual(classify("விலையை உறுதியாக சொல்லக்கூடாது."), "prohibited")


class ChunkingTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_condition_stays_in_same_chunk_as_rule(self):
        path = self.tmp / "policy.docx"
        make_docx(path, [
            ("Heading1", "5. Refunds"),
            (None, "If the customer asks for a refund, the agent must explain the 7-day return policy."),
        ])
        result = ingest_document(path, "C1", "DOC1", "Telecalling Policy", "1.2", "2026-01-01")
        rule_chunks = [c for c in result["chunks"] if c["metadata"]["category"] == "mandatory"]
        self.assertEqual(len(rule_chunks), 1)
        self.assertIn("If the customer asks", rule_chunks[0]["text"])
        self.assertIn("must explain", rule_chunks[0]["text"])

    def test_context_line_has_document_version_and_section(self):
        path = self.tmp / "policy.docx"
        make_docx(path, [("Heading1", "4.2 Mandatory disclosure"), (None, "Agent must state the fee.")])
        result = ingest_document(path, "C1", "DOC1", "Telecalling Policy", "1.2", "2026-01-01")
        chunk = result["chunks"][0]
        self.assertEqual(chunk["context"], "Telecalling Policy v1.2 | 4.2 Mandatory disclosure")
        self.assertEqual(chunk["metadata"]["company_id"], "C1")

    def test_long_paragraph_split_only_at_sentence_ends(self):
        sentences = [f"Sentence number {i} explains one product detail in plain words." for i in range(60)]
        pieces = pack_sentences(" ".join(sentences), MAX_CHARS)
        self.assertGreater(len(pieces), 1)
        for piece in pieces:
            self.assertLessEqual(len(piece), MAX_CHARS)
            self.assertTrue(piece.endswith("."))

    def test_rules_are_pending_approval(self):
        path = self.tmp / "policy.docx"
        make_docx(path, [(None, "Agent must greet the customer."), (None, "Agent must not promise a discount.")])
        result = ingest_document(path, "C1", "DOC1", "Telecalling Policy", "1.2")
        self.assertEqual(result["document"]["status"], "pending_approval")
        self.assertTrue(all(r["needs_review"] for r in result["rules"]))
        self.assertEqual(result["summary"]["rules_by_category"]["mandatory"], 1)
        self.assertEqual(result["summary"]["rules_by_category"]["prohibited"], 1)
        self.assertIn("effective_date_missing", " ".join(result["warnings"]))

    def test_chunk_ids_are_unique(self):
        path = self.tmp / "policy.docx"
        make_docx(path, [(None, "Agent must greet."), (None, "Agent may offer a warranty.")])
        result = ingest_document(path, "C1", "DOC1", "Policy", "1")
        ids = [c["chunk_id"] for c in result["chunks"]]
        self.assertEqual(len(ids), len(set(ids)))


try:
    import fitz  # noqa: F401
    HAVE_PDF = True
except ImportError:
    HAVE_PDF = False


@unittest.skipUnless(HAVE_PDF, "PyMuPDF not installed (pip install pymupdf)")
class PdfTests(unittest.TestCase):
    def test_pdf_pages_recorded(self):
        import fitz
        tmp = Path(tempfile.mkdtemp())
        try:
            path = tmp / "policy.pdf"
            doc = fitz.open()
            page = doc.new_page()
            page.insert_text((72, 72), "Agent must greet the customer.")
            doc.save(str(path))
            doc.close()
            result = ingest_document(path, "C1", "DOC1", "Policy", "1")
            self.assertEqual(result["chunks"][0]["metadata"]["page"], 1)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
