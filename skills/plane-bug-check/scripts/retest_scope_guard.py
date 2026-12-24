#!/usr/bin/env python3
"""Fail closed when a Plane bug retest ledger is narrower than the ticket scope.

Scope floor is the union of:
  - the original issue description table rows;
  - every full 9-column list posted in comments (the largest such table);
  - the latest declared residual list (including historical four-column tables).

The latest "最新剩余 N 个" table is a residual list, not permission to forget the
original rows. A ledger that only has the residual rows must fail this guard.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


from retest_comment import Comment, HEADERS, LEGACY_HEADERS, Table, declared_count


def _is_scope_table(table: Table) -> bool:
    header = table.header
    return (
        len(header) >= 4
        and header[0] == "#"
        and any("平台" in cell for cell in header[:3])
        and any("问题" in cell or "事件" in cell for cell in header)
    )


def inspect_issue(issue_json: dict) -> dict:
    issue = issue_json.get("issue") or {}
    description_tables = [t for t in Comment(issue.get("description_html") or "").tables if _is_scope_table(t)]
    description_rows = sum(len(t.rows) for t in description_tables)
    description_ids = [row_id for t in description_tables for row_id in t.row_ids]

    full_lists: list[dict] = []
    residuals: list[dict] = []
    for comment in issue_json.get("comments") or []:
        parsed = Comment(comment.get("comment_html") or "")
        identity = {"comment_id": comment.get("id"), "created_at": comment.get("created_at")}
        residual_ids: list[str] = []
        residual_section = False
        for table in parsed.tables:
            if declared_count(table.preceding_text) is not None:
                residual_section = True
            elif "全量清单" in table.preceding_text:
                residual_section = False
            if table.header == LEGACY_HEADERS or (residual_section and table.header == HEADERS):
                residual_ids.extend(table.row_ids)
            elif _is_scope_table(table):
                full_lists.append({**identity, "rows": len(table.rows), "ids": table.row_ids})
        if residual_ids or declared_count(parsed.outside_text) == 0:
            residuals.append({**identity, "rows": len(residual_ids), "ids": residual_ids})

    full_lists.sort(key=lambda item: (item["created_at"] or "", item["comment_id"] or ""))
    residuals.sort(key=lambda item: (item["created_at"] or "", item["comment_id"] or ""))
    max_full = max(full_lists, key=lambda item: item["rows"], default=None)
    latest_residual = residuals[-1] if residuals else None
    scope_floor = max(description_rows, max_full["rows"] if max_full else 0)

    return {
        "issue": issue.get("sequence_id") or issue.get("name"),
        "description_rows": description_rows,
        "description_ids": description_ids,
        "full_lists": full_lists,
        "max_full_list": max_full,
        "latest_residual": latest_residual,
        "scope_floor": scope_floor,
    }


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Guard Plane retest scope against narrowed ledgers.")
    parser.add_argument("--issue", required=True, help="JSON from `plane.sh issue <id> --comments`")
    parser.add_argument("--ledger", required=True, help="retest coverage ledger JSON")
    parser.add_argument("--json", action="store_true", help="print a JSON report")
    args = parser.parse_args(argv)

    try:
        issue_json = json.loads(Path(args.issue).read_text(encoding="utf-8"))
        ledger = json.loads(Path(args.ledger).read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        print(f"[fatal] file not found: {exc.filename}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"[fatal] invalid JSON: {exc}", file=sys.stderr)
        return 2

    scope = inspect_issue(issue_json)
    requirements = ledger.get("requirements") or ledger.get("items") or []
    ledger_rows = len(requirements) if isinstance(requirements, list) else 0
    residual_rows = scope["latest_residual"]["rows"] if scope["latest_residual"] else 0

    errors: list[str] = []
    if ledger_rows < scope["scope_floor"]:
        errors.append(
            "SCOPE_TOO_NARROW: "
            f"ledger rows={ledger_rows} < scope floor={scope['scope_floor']} "
            f"(description={scope['description_rows']}, "
            f"max full comment list={scope['max_full_list']['rows'] if scope['max_full_list'] else 0})"
        )
    if ledger_rows < residual_rows:
        errors.append(
            f"RESIDUAL_ROWS_MISSING: ledger rows={ledger_rows} < latest residual rows={residual_rows}"
        )

    report = {
        "issue": scope["issue"],
        "ledger_rows": ledger_rows,
        "scope_floor": scope["scope_floor"],
        "description_rows": scope["description_rows"],
        "max_full_list": scope["max_full_list"],
        "latest_residual": scope["latest_residual"],
        "errors": errors,
    }

    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"issue={scope['issue']} ledger_rows={ledger_rows} scope_floor={scope['scope_floor']}")
        print(
            f"description_rows={scope['description_rows']} "
            f"max_full_list={scope['max_full_list']['rows'] if scope['max_full_list'] else 0} "
            f"latest_residual={residual_rows}"
        )
        for error in errors:
            print(f"[error] {error}")

    if errors:
        print("RETEST_SCOPE_INCOMPLETE", file=sys.stderr)
        return 1
    print("RETEST_SCOPE_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
