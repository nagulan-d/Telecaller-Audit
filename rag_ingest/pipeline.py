"""Ingests one company document: validate -> extract -> sections -> rules -> chunks.

The output is for review. Nothing here is treated as an official rule until a person
approves it (status "pending_approval" in DECISIONS.md).
"""
from __future__ import annotations

from dataclasses import asdict
from pathlib import Path

from .chunking import build_chunks
from .extract import SUPPORTED_EXTENSIONS, ExtractionError, attach_sections, extract_file
from .rules import classify, extract_rules


class IngestError(Exception):
    """The document cannot be ingested. The message is safe to show users."""


def validate_file(path: Path, max_mb: float = 50) -> None:
    if not path.exists():
        raise IngestError("File not found.")
    if path.suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise IngestError(f"'{path.suffix}' is not supported. Use PDF, DOCX or TXT.")
    size = path.stat().st_size
    if size == 0:
        raise IngestError("The file is empty.")
    if size > max_mb * 1024 * 1024:
        raise IngestError(f"File is larger than the {max_mb:.0f} MB limit.")


def ingest_document(path: Path, company_id: str, document_id: str, document_name: str,
                    version: str, effective_date: str | None = None, max_mb: float = 50) -> dict:
    validate_file(path, max_mb)
    try:
        extracted = extract_file(path)
    except ExtractionError as exc:
        raise IngestError(str(exc)) from exc

    if not extracted.blocks:
        raise IngestError("No text could be extracted. A scanned PDF needs OCR, which is not in this prototype yet.")

    attach_sections(extracted.blocks)
    rules = extract_rules(extracted.blocks, document_id, version)
    rules_by_block = {r.block_index: r for r in rules}
    rule_categories = {b.index: classify(b.text) for b in extracted.blocks if b.kind != "heading"}

    meta = {
        "company_id": company_id,
        "document_id": document_id,
        "document_name": document_name,
        "version": version,
        "effective_date": effective_date,
    }
    chunks, chunk_warnings = build_chunks(extracted.blocks, meta, rules_by_block, rule_categories)

    warnings = list(extracted.warnings) + chunk_warnings
    if effective_date is None:
        warnings.append("effective_date_missing: outdated documents cannot be detected without it")
    if not rules:
        warnings.append("no_rules_detected: review the document manually")

    counts = {"mandatory": 0, "prohibited": 0, "optional": 0}
    for r in rules:
        counts[r.category] += 1

    return {
        "document": {
            "company_id": company_id,
            "document_id": document_id,
            "document_name": document_name,
            "version": version,
            "effective_date": effective_date,
            "source_file": path.name,
            "status": "pending_approval",
        },
        "summary": {
            "blocks": len(extracted.blocks),
            "chunks": len(chunks),
            "rules": len(rules),
            "rules_by_category": counts,
            "page_count": extracted.page_count,
        },
        "rules": [asdict(r) for r in rules],
        "chunks": [
            {"chunk_id": c.chunk_id, "text": c.text, "context": c.context,
             "embedding_input": c.embedding_input, "metadata": c.metadata, "rule_ids": c.rule_ids}
            for c in chunks
        ],
        "warnings": warnings,
    }
