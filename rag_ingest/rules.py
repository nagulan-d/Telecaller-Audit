"""Labels paragraphs as mandatory, prohibited, optional or plain information.

This is a rule-based first pass. Every label is a suggestion. Extracted rules are
stored as pending_approval and need a person to approve them (see DECISIONS.md).
Tamil marker words are a first list and must be checked by a Tamil-speaking reviewer.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

from .extract import Block

# Order matters: prohibited is checked first, because "must not" also contains "must".
PROHIBITED_PATTERNS = [
    r"\bmust not\b", r"\bmustn't\b", r"\bshall not\b", r"\bnever\b", r"\bdo not\b",
    r"\bdon't\b", r"\bdoes not\b", r"\bprohibited\b", r"\bnot allowed\b", r"\bshould not\b", r"\bcannot\b",
]
MANDATORY_PATTERNS = [r"\bmust\b", r"\bshall\b", r"\bmandatory\b", r"\brequired\b", r"\balways\b"]
OPTIONAL_PATTERNS = [r"\bmay\b", r"\brecommended\b", r"\bshould\b"]

# Tamil markers use plain substring matching, because \b does not work reliably with Tamil script.
TAMIL_PROHIBITED = ["கூடாது"]   # "must not / not allowed"
TAMIL_MANDATORY = ["கட்டாயம்"]    # "mandatory / must"

RULE_CATEGORIES = ("mandatory", "prohibited", "optional")


def classify(text: str) -> str:
    lowered = text.lower()
    if any(re.search(p, lowered) for p in PROHIBITED_PATTERNS) or any(m in text for m in TAMIL_PROHIBITED):
        return "prohibited"
    if any(re.search(p, lowered) for p in MANDATORY_PATTERNS) or any(m in text for m in TAMIL_MANDATORY):
        return "mandatory"
    if any(re.search(p, lowered) for p in OPTIONAL_PATTERNS):
        return "optional"
    return "information"


@dataclass
class Rule:
    rule_id: str
    category: str
    text: str
    section: str
    page: int | None
    block_index: int
    document_id: str
    version: str
    status: str = "pending_approval"
    needs_review: bool = True


def extract_rules(blocks: list[Block], document_id: str, version: str) -> list[Rule]:
    rules: list[Rule] = []
    for b in blocks:
        if b.kind == "heading":
            continue
        category = classify(b.text)
        if category not in RULE_CATEGORIES:
            continue
        rules.append(Rule(
            rule_id=f"{document_id}-R{len(rules) + 1:03d}",
            category=category,
            text=b.text,
            section=b.section,
            page=b.page,
            block_index=b.index,
            document_id=document_id,
            version=version,
        ))
    return rules
