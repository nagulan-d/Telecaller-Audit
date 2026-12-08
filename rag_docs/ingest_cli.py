r"""Ingest one company document and write the rules and chunks to JSON for review.

Example:
  python ingest_cli.py "C:\policies\telecalling_policy.docx" --company COMP001 --doc-id DOC001 ^
      --name "Telecalling Policy" --version 1.2 --effective-date 2026-01-01 --out result.json
"""
import argparse
import json
import sys
from pathlib import Path

from rag_ingest.pipeline import IngestError, ingest_document


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    p = argparse.ArgumentParser(description="Extract rules and chunks from one company document")
    p.add_argument("file", type=Path)
    p.add_argument("--company", required=True)
    p.add_argument("--doc-id", required=True)
    p.add_argument("--name", required=True, help="human-readable document name")
    p.add_argument("--version", required=True)
    p.add_argument("--effective-date", default=None, help="YYYY-MM-DD, if the document states one")
    p.add_argument("--out", type=Path, default=None)
    args = p.parse_args()

    try:
        result = ingest_document(args.file, args.company, args.doc_id, args.name, args.version, args.effective_date)
    except IngestError as exc:
        print(f"Cannot ingest: {exc}", file=sys.stderr)
        return 2

    text = json.dumps(result, ensure_ascii=False, indent=2)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
        s = result["summary"]
        print(f"Saved {args.out}: {s['rules']} rules, {s['chunks']} chunks. Review before approval.")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
