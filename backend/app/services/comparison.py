import csv
import difflib
import hashlib
import io
import json
import re
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, PageExtraction

SPACE_RE = re.compile(r"\s+")
HEADING_RE = re.compile(r"^(?:\d+(?:\.\d+)*[.)]?\s+.{2,100}|[A-Z][A-Z0-9 &/,():-]{3,90})$")
SENTENCE_END = re.compile(r"[.!?][\"')\]]?$")


def normalize(value: str) -> str:
    return SPACE_RE.sub(" ", (value or "").replace("\u00a0", " ")).strip().casefold()


def stable_id(kind: str, *parts: str) -> str:
    digest = hashlib.sha256("::".join((kind, *parts)).encode("utf-8")).hexdigest()[:16]
    return f"{kind}-{digest}"


def _load(db: Session, document_id: UUID):
    document = db.get(Document, document_id)
    if document is None:
        raise LookupError(f"Document {document_id} not found")
    pages = db.scalars(
        select(PageExtraction).where(PageExtraction.document_id == document_id)
        .order_by(PageExtraction.page_number)
    ).all()
    if len(pages) != document.page_count or document.extraction_status not in {"completed", "completed_with_warnings"}:
        raise ValueError(f"Document '{document.original_filename}' must be fully extracted before comparison")
    return document, pages


def _section_units(pages):
    sections = []
    current = {"title": "Introduction", "text": [], "pages": [], "blocks": []}
    for page in pages:
        lines = [line.strip() for line in (page.extracted_text or "").splitlines() if line.strip()]
        for line in lines:
            if len(line) <= 100 and HEADING_RE.match(line) and not SENTENCE_END.search(line):
                if current["text"] or current["blocks"]:
                    sections.append(current)
                current = {"title": line, "text": [], "pages": [], "blocks": []}
            else:
                current["text"].append(line)
                if page.page_number not in current["pages"]:
                    current["pages"].append(page.page_number)
        for index, block in enumerate(page.blocks or []):
            if block.get("type") in {"table", "figure", "chart"}:
                current["blocks"].append({"page_number": page.page_number, "block_index": index,
                                          "type": block.get("type"), "bbox": block.get("bbox")})
    if current["text"] or current["blocks"] or not sections:
        sections.append(current)
    for section in sections:
        section["text"] = "\n".join(section["text"])
    return sections


def _text_diff(left_pages, right_pages):
    left_by_page = {page.page_number: page for page in left_pages}
    right_by_page = {page.page_number: page for page in right_pages}
    changes = []
    for page_number in sorted(set(left_by_page) | set(right_by_page)):
        left, right = left_by_page.get(page_number), right_by_page.get(page_number)
        old, new = left.extracted_text if left else "", right.extracted_text if right else ""
        if normalize(old) == normalize(new):
            continue
        old_lines = [line.strip() for line in old.splitlines() if line.strip()]
        new_lines = [line.strip() for line in new.splitlines() if line.strip()]
        matcher = difflib.SequenceMatcher(a=[normalize(x) for x in old_lines],
                                          b=[normalize(x) for x in new_lines], autojunk=False)
        for tag, i1, i2, j1, j2 in matcher.get_opcodes():
            if tag == "equal":
                continue
            before, after = old_lines[i1:i2], new_lines[j1:j2]
            kind = "modified" if before and after else "removed" if before else "added"
            changes.append({
                "id": stable_id("text", str(page_number), tag, "\n".join(before), "\n".join(after)),
                "kind": kind, "page_number_before": page_number if left else None,
                "page_number_after": page_number if right else None, "before": before, "after": after,
                "evidence": [
                    {"document_side": "before", "page_number": page_number, "text": "\n".join(before)} if before else None,
                    {"document_side": "after", "page_number": page_number, "text": "\n".join(after)} if after else None,
                ],
            })
    return changes


def _table_blocks(pages):
    items = []
    for page in pages:
        for index, block in enumerate(page.blocks or []):
            if block.get("type") == "table":
                metadata = block.get("metadata") or {}
                items.append({"page_number": page.page_number, "block_index": index, "bbox": block.get("bbox"),
                              "rows": [[str(cell or "") for cell in row] for row in (metadata.get("rows") or [])],
                              "text": block.get("text", "")})
    return items


def _table_diff(left_pages, right_pages):
    left, right = _table_blocks(left_pages), _table_blocks(right_pages)
    changes = []
    for index in range(max(len(left), len(right))):
        old = left[index] if index < len(left) else None
        new = right[index] if index < len(right) else None
        old_rows, new_rows = old["rows"] if old else [], new["rows"] if new else []
        if old_rows == new_rows:
            continue
        cells = []
        for row_index in range(max(len(old_rows), len(new_rows))):
            old_row = old_rows[row_index] if row_index < len(old_rows) else []
            new_row = new_rows[row_index] if row_index < len(new_rows) else []
            for col_index in range(max(len(old_row), len(new_row))):
                before = old_row[col_index] if col_index < len(old_row) else None
                after = new_row[col_index] if col_index < len(new_row) else None
                if before != after:
                    cells.append({"row": row_index + 1, "column": col_index + 1, "before": before, "after": after,
                                  "kind": "modified" if before is not None and after is not None else "removed" if before is not None else "added"})
        kind = "added" if old is None else "removed" if new is None else "modified"
        changes.append({
            "id": stable_id("table", str(index), json.dumps(old_rows, ensure_ascii=False), json.dumps(new_rows, ensure_ascii=False)),
            "kind": kind, "table_index": index,
            "page_number_before": old["page_number"] if old else None,
            "page_number_after": new["page_number"] if new else None,
            "bbox_before": old["bbox"] if old else None, "bbox_after": new["bbox"] if new else None,
            "cells": cells, "rows_before": old_rows, "rows_after": new_rows,
        })
    return changes


def _section_diff(left_pages, right_pages):
    left = _section_units(left_pages)
    right = _section_units(right_pages)
    left_map = {normalize(item["title"]): item for item in left}
    right_map = {normalize(item["title"]): item for item in right}
    changes = []
    for key in sorted(set(left_map) | set(right_map)):
        old, new = left_map.get(key), right_map.get(key)
        old_text, new_text = old["text"] if old else "", new["text"] if new else ""
        if old is not None and new is not None and normalize(old_text) == normalize(new_text) and old["blocks"] == new["blocks"]:
            continue
        kind = "added" if old is None else "removed" if new is None else "modified"
        changes.append({
            "id": stable_id("section", key, old_text, new_text), "kind": kind,
            "title_before": old["title"] if old else None, "title_after": new["title"] if new else None,
            "pages_before": old["pages"] if old else [], "pages_after": new["pages"] if new else [],
            "text_before": old_text, "text_after": new_text,
            "visual_blocks_before": old["blocks"] if old else [], "visual_blocks_after": new["blocks"] if new else [],
        })
    return changes


def compare_documents(db: Session, before_id: UUID, after_id: UUID) -> dict:
    before_record = db.get(Document, before_id)
    after_record = db.get(Document, after_id)
    if before_record is None or after_record is None:
        missing = before_id if before_record is None else after_id
        raise LookupError(f"Document {missing} not found")
    if before_id == after_id:
        raise ValueError("Choose two different documents to compare")
    before, before_pages = _load(db, before_id)
    after, after_pages = _load(db, after_id)
    text_changes = _text_diff(before_pages, after_pages)
    table_changes = _table_diff(before_pages, after_pages)
    section_changes = _section_diff(before_pages, after_pages)
    counts = {}
    for group in (text_changes, table_changes, section_changes):
        for item in group:
            counts[item["kind"]] = counts.get(item["kind"], 0) + 1
    return {
        "comparison_id": stable_id("comparison", str(before.id), str(after.id), before.sha256, after.sha256),
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "alignment": "page_number_and_table_order",
        "documents": {
            "before": {"id": str(before.id), "filename": before.original_filename, "sha256": before.sha256,
                       "page_count": before.page_count, "created_at": before.created_at.isoformat() if before.created_at else None},
            "after": {"id": str(after.id), "filename": after.original_filename, "sha256": after.sha256,
                      "page_count": after.page_count, "created_at": after.created_at.isoformat() if after.created_at else None},
        },
        "summary": {
            "text_changes": len(text_changes), "table_changes": len(table_changes),
            "section_changes": len(section_changes), "total_changes": sum(counts.values()),
            "added": counts.get("added", 0), "removed": counts.get("removed", 0),
            "modified": counts.get("modified", 0),
        },
        "text_changes": text_changes, "table_changes": table_changes, "section_changes": section_changes,
        "limitations": [
            "Text is aligned by physical page number; page insertions or reflow can create noisy diffs.",
            "Tables are paired by extraction order, not semantic table identity.",
            "Section boundaries use heading-like text heuristics; verify results against source pages.",
            "OCR and heuristic table extraction errors can appear as document changes.",
        ],
    }


def export_comparison(report: dict, export_format: str, change_ids: list[str] | None = None) -> tuple[str, str, str]:
    selected = set(change_ids or [])
    groups = ("text_changes", "table_changes", "section_changes")
    data = {key: [item for item in report[key] if not selected or item["id"] in selected] for key in groups}
    if selected and not any(data.values()):
        raise ValueError("None of the selected change IDs exist in this comparison")
    export = {**report, **data}
    stem = "document-comparison"
    if export_format == "json":
        return json.dumps(export, ensure_ascii=False, indent=2), "application/json", stem + ".json"
    if export_format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["change_id", "category", "kind", "before_page", "after_page", "label", "before", "after", "evidence"])
        for key in groups:
            for item in data[key]:
                writer.writerow([
                    item["id"], key.removesuffix("_changes"), item["kind"],
                    item.get("page_number_before") or (item.get("pages_before") or [None])[0],
                    item.get("page_number_after") or (item.get("pages_after") or [None])[0],
                    item.get("title_before") or item.get("title_after") or f"Table {item.get('table_index', '')}",
                    json.dumps(item.get("before", item.get("text_before", item.get("rows_before"))), ensure_ascii=False),
                    json.dumps(item.get("after", item.get("text_after", item.get("rows_after"))), ensure_ascii=False),
                    json.dumps(item.get("evidence", item.get("cells", [])), ensure_ascii=False),
                ])
        return output.getvalue(), "text/csv; charset=utf-8", stem + ".csv"
    if export_format == "markdown":
        lines = ["# Document comparison", "", f"Before: {report['documents']['before']['filename']}",
                 f"After: {report['documents']['after']['filename']}", "",
                 f"Total changes: {sum(len(data[key]) for key in groups)}", ""]
        for key, heading in (("text_changes", "Text changes"), ("table_changes", "Table changes"), ("section_changes", "Section changes")):
            lines.extend([f"## {heading}", ""])
            for item in data[key]:
                lines.append(f"### {item['kind'].title()} · {item['id']}")
                if key == "text_changes":
                    lines.extend([f"Page {item.get('page_number_before') or item.get('page_number_after')}", "",
                                  "Before:", "\n".join(item["before"]), "", "After:", "\n".join(item["after"]), ""])
                elif key == "table_changes":
                    lines.append(f"Pages: {item.get('page_number_before')} -> {item.get('page_number_after')}")
                    for cell in item["cells"]:
                        lines.append(f"- Row {cell['row']}, column {cell['column']}: {cell['before']!r} -> {cell['after']!r}")
                    lines.append("")
                else:
                    lines.extend([f"Pages: {item['pages_before']} -> {item['pages_after']}", "",
                                  "Before:", item["text_before"] or "No section content", "",
                                  "After:", item["text_after"] or "No section content", ""])
        lines.extend(["## Method limitations", *[f"- {item}" for item in report["limitations"]]])
        return "\n".join(lines), "text/markdown; charset=utf-8", stem + ".md"
    raise ValueError("Unsupported export format. Choose json, csv, or markdown.")
