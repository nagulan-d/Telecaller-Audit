# Company Policy & Script Intelligence (RAG), Phase 2: Ingestion

Phase 2 covers: text extraction, rule labelling, chunking, and metadata for company documents.
Retrieval, the LLM judge and the database come in later phases.

See `DECISIONS.md` for the answers that shaped this phase.

## What it does

1. Validates the file (type, size, not empty).
2. Extracts text from TXT, DOCX and PDF, keeping headings, tables and page numbers (PDF).
3. Attaches each paragraph to its section heading.
4. Labels paragraphs as **mandatory**, **prohibited**, **optional** or **information** (rule-based first pass).
5. Splits text into chunks. Rules stay whole, with their conditions. Long text is split only at sentence ends.
6. Adds a context line to each chunk (document, version, section, page), so retrieved chunks make sense alone.
7. Marks every rule `pending_approval` with `needs_review: true`.

## Files

```
rag_prototype/
├─ rag_ingest/
│  ├─ extract.py    TXT / DOCX / PDF text extraction, headings, sections
│  ├─ rules.py      mandatory / prohibited / optional labels (English + Tamil markers)
│  ├─ chunking.py   chunk rules, sentence-safe splitting, context lines
│  └─ pipeline.py   validate -> extract -> rules -> chunks -> JSON
├─ ingest_cli.py    run one document and write JSON for review
├─ tests/test_ingest.py
├─ examples/        SYNTHETIC policy and its ingestion result (not a real company document)
└─ DECISIONS.md
```

## Setup (Windows PowerShell)

Python 3.12 and a virtual environment, as in the ASR prototype:

```powershell
cd C:\path\to\rag_prototype
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install pymupdf
```

Phase 2 uses only the standard library, except PyMuPDF for PDF files. The DOCX and TXT paths need no packages.

## Run the tests

```powershell
python -m unittest discover -s tests -v
```

PDF tests run only when PyMuPDF is installed. The first full run on your machine is the real check.

## Ingest a document

```powershell
python ingest_cli.py "C:\policies\telecalling_policy.docx" --company COMP001 --doc-id DOC001 --name "Telecalling Policy" --version 1.2 --effective-date 2026-01-01 --out "C:\policies\DOC001_review.json"
```

Read the output before approving anything:
- `rules`: check each category. A wrong label is a sign the marker list needs work.
- `warnings`: `effective_date_missing`, `no_rules_detected`, `long_rule_split_*`, `page_N_no_text_needs_ocr`, `pdf_tables_extracted_as_text_only`.

## Known limits of Phase 2

- **Rule labels are keyword-based.** "Always available" in a product description becomes a mandatory rule. Every rule therefore needs human approval.
- **Tamil markers are a first list** (`கட்டாயம்` for mandatory, `கூடாது` for prohibited). They need a Tamil-speaking reviewer. Tanglish sentences that mix English modals ("must") and Tamil words are only partly covered.
- **Scanned PDFs are not read.** Pages without text are reported in warnings. OCR (Tesseract) is a later addition.
- **PDF tables become plain text rows.** Columns can lose their meaning. Price tables must be checked by a person.
- **DOCX has no fixed page numbers**, so DOCX chunks have `page: null`. Section names are kept.
- **Chunk size** is set to 900 characters for normal text and 2000 for rules. These values are not yet tested against retrieval quality; Phase 3 will compare them.
- **Storage is not included.** The output is JSON. PostgreSQL and pgvector come in Phase 5.
- The PDF extraction path could not be run in the environment where this was written, because PyMuPDF could not be installed there. The first real PDF run is on your machine.
