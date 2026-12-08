"""Splits blocks into searchable chunks.

Rules:
- Each paragraph is one chunk. Conditions in the same paragraph stay with the rule.
- A mandatory or prohibited paragraph is kept whole up to MAX_RULE_CHARS.
- Other long paragraphs are split only at sentence ends, never mid-sentence.
- Every chunk text starts with a context line (document, version, section, page),
  so the chunk still makes sense when it is retrieved alone.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .extract import Block

MAX_CHARS = 900
MAX_RULE_CHARS = 2000
SENTENCE_END = re.compile(r"(?<=[.!?।])\s+")  # includes the Devanagari danda, used in some Indian text


@dataclass
class Chunk:
    chunk_id: str
    text: str                      # the policy text itself
    context: str                   # document / version / section / page line
    metadata: dict = field(default_factory=dict)
    rule_ids: list[str] = field(default_factory=list)

    @property
    def embedding_input(self) -> str:
        return f"{self.context}\n{self.text}"


def split_sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_END.split(text.strip()) if s.strip()]


def pack_sentences(text: str, max_chars: int) -> list[str]:
    pieces: list[str] = []
    current = ""
    for sentence in split_sentences(text):
        if current and len(current) + 1 + len(sentence) > max_chars:
            pieces.append(current)
            current = sentence
        else:
            current = f"{current} {sentence}".strip()
    if current:
        pieces.append(current)
    return pieces


def build_chunks(blocks: list[Block], meta: dict, rules_by_block: dict[int, object],
                 rule_categories: dict[int, str]) -> tuple[list[Chunk], list[str]]:
    chunks: list[Chunk] = []
    warnings: list[str] = []
    for b in blocks:
        if b.kind == "heading":
            continue  # headings are used as context for chunks, not stored alone
        is_rule = rule_categories.get(b.index) in ("mandatory", "prohibited")
        limit = MAX_RULE_CHARS if is_rule else MAX_CHARS
        if len(b.text) <= limit:
            pieces = [b.text]
        else:
            pieces = pack_sentences(b.text, limit)
            if is_rule:
                warnings.append(f"long_rule_split_block_{b.index}: check that conditions stay with the rule")

        context = f"{meta['document_name']} v{meta['version']} | {b.section}"
        if b.page is not None:
            context += f" | p.{b.page}"

        rule = rules_by_block.get(b.index)
        for piece in pieces:
            chunk_id = f"{meta['document_id']}-C{len(chunks) + 1:04d}"
            chunks.append(Chunk(
                chunk_id=chunk_id,
                text=piece,
                context=context,
                metadata={
                    "company_id": meta["company_id"],
                    "document_id": meta["document_id"],
                    "document_name": meta["document_name"],
                    "version": meta["version"],
                    "effective_date": meta.get("effective_date"),
                    "section": b.section,
                    "page": b.page,
                    "block_index": b.index,
                    "category": rule_categories.get(b.index, "information"),
                },
                rule_ids=[rule.rule_id] if rule is not None else [],
            ))
    return chunks, warnings
