"""Adapter for rag_prototype (rag_ingest policy & script intelligence)."""
from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

from backend import store
from rag_ingest.pipeline import IngestError, ingest_document


def get_status() -> Dict[str, Any]:
    idx = store.load_knowledge_index()
    n_docs = len(idx.get("documents", []))
    return {
        "id": "rag",
        "status": "idle",
        "last_run": None,
        "indicator": f"{n_docs} policy document(s) indexed",
        "models": ["rag_ingest (rule + chunk extractor)"],
    }


def list_documents() -> List[Dict[str, Any]]:
    idx = store.load_knowledge_index()
    docs = []
    for d in idx.get("documents", []):
        docs.append({
            "document_id": d["document_id"],
            "name": d["name"],
            "type": d["type"],
            "category": d.get("category", "Policy"),
            "status": d.get("status", "completed"),
            "pages": d.get("pages"),
            "uploaded_at": d["uploaded_at"],
        })
    return docs


def ingest_policy_file(
    file_path: Path,
    document_id: str,
    name: str,
    company_id: str = "DEFAULT",
    version: str = "1.0",
    effective_date: Optional[str] = None,
) -> Dict[str, Any]:
    result = ingest_document(
        path=file_path,
        company_id=company_id,
        document_id=document_id,
        document_name=name,
        version=version,
        effective_date=effective_date,
    )
    now = datetime.now(timezone.utc).isoformat()
    doc_entry = {
        "document_id": document_id,
        "name": name,
        "type": file_path.suffix.lstrip(".").upper() or "TXT",
        "category": "Policy",
        "status": "completed",
        "pages": result["summary"].get("page_count"),
        "uploaded_at": now,
        "rules": result.get("rules", []),
        "chunks": result.get("chunks", []),
        "warnings": result.get("warnings", []),
    }
    idx = store.load_knowledge_index()
    docs = [d for d in idx.get("documents", []) if d["document_id"] != document_id]
    docs.insert(0, doc_entry)
    idx["documents"] = docs
    store.save_knowledge_index(idx)
    return {
        "document_id": doc_entry["document_id"],
        "name": doc_entry["name"],
        "type": doc_entry["type"],
        "category": doc_entry["category"],
        "status": doc_entry["status"],
        "pages": doc_entry["pages"],
        "uploaded_at": doc_entry["uploaded_at"],
    }


def search_policies(query: str, top_k: int = 10) -> List[Dict[str, Any]]:
    q_tokens = set(re.findall(r"[a-z0-9\u0B80-\u0BFF]+", query.lower()))
    if not q_tokens:
        return []

    idx = store.load_knowledge_index()
    hits: List[Dict[str, Any]] = []
    for doc in idx.get("documents", []):
        for chunk in doc.get("chunks", []):
            text = chunk.get("text", "")
            c_tokens = set(re.findall(r"[a-z0-9\u0B80-\u0BFF]+", text.lower()))
            overlap = len(q_tokens & c_tokens)
            if overlap > 0:
                score = round(overlap / max(1, len(q_tokens)), 3)
                meta = chunk.get("metadata", {})
                hits.append({
                    "document_name": doc["name"],
                    "page": meta.get("page"),
                    "section": meta.get("section"),
                    "text": text,
                    "score": score,
                })
    hits.sort(key=lambda h: h["score"] or 0.0, reverse=True)
    return hits[:top_k]


def get_ingested_policy_rules(limit: int = 12) -> List[str]:
    """Return mandatory/prohibited rule texts from ingested docs to augment NLP policy checks."""
    idx = store.load_knowledge_index()
    rules: List[str] = []
    for doc in idx.get("documents", []):
        for r in doc.get("rules", []):
            if r.get("category") in ("mandatory", "prohibited") and r.get("text"):
                rules.append(r["text"])
                if len(rules) >= limit:
                    return rules
    return rules
