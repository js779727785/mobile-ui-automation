#!/usr/bin/env python3
"""Validate a tracking/requirement audit coverage ledger before conclusions are published.

The audit ledger is intentionally simple JSON so it can be written during an audit or a
bug retest without depending on external platforms or SDKs.
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

CONCLUSIONS = {
    "compliant",
    "defect",
    "partial",
    "pending_acceptance",
    "not_observed",
    "insufficient_evidence",
    "not_applicable",
    "conflict",
}
CONCLUSION_ALIASES = {
    "符合": "compliant",
    "缺陷": "defect",
    "部分符合": "partial",
    "待验收": "pending_acceptance",
    "未观测": "not_observed",
    "证据不足": "insufficient_evidence",
    "不适用": "not_applicable",
    "需求冲突": "conflict",
}
KINDS = {"analytics", "behavior", "contract", "ui", "localization", "compatibility", "data"}
EVIDENCE_CLASSES = {"static", "test", "runtime", "deployment", "mixed"}
REGRESSION_STATUSES = {"new", "still_exists", "partial", "fixed", "insufficient_evidence"}
REGRESSION_ALIASES = {
    "新增": "new",
    "仍存在": "still_exists",
    "部分解决": "partial",
    "已解决": "fixed",
    "证据不足": "insufficient_evidence",
}
SCENARIO_KEYS = {
    "happy_path",
    "failure_fallback",
    "cancel_back_close",
    "duplicate_reentry_cache",
    "retry_resume_recovery_compensation",
    "async_first_frame_late_data",
    "cold_warm_background",
    "guest_login_account_switch",
    "all_entry_points",
    "all_channels_platforms",
    "config_missing_invalid_compatibility",
}
META_FIELDS = [
    "mode",
    "requirement_url",
    "requirement_revision",
    "requirement_read_at",
    "platforms",
    "repositories",
    "evidence_boundary",
    "scenario_coverage",
    "audit_rounds",
    "discovery",
]
COMMON_FIELDS = ["id", "source", "requirement", "platforms", "kind", "scenarios", "code_paths", "conclusion"]
ANALYTICS_FIELDS = [
    "event_or_action",
    "trigger",
    "public_params",
    "private_params",
    "dedup",
    "correlation_ids",
    "final_payload",
]
ISSUE_FIELDS = [
    "id",
    "platform",
    "priority",
    "title",
    "repro",
    "current",
    "expected",
    "impact",
    "source",
    "evidence_class",
    "requirement_ids",
    "regression_status",
]
ROUND_TYPES = {"pass_1", "adversarial_pass", "final_reconcile"}
ROUND_FIELDS = [
    "round",
    "scope",
    "new_issue_count",
    "merged_issue_count",
    "rejected_candidate_count",
    "notes",
]
DISCOVERY_INT_FIELDS = [
    "event_matrix_rows",
    "initial_issue_count",
    "final_issue_count",
    "added_root_causes",
    "merged_count",
    "removed_count",
]
EXCLUDED_FIELDS = ["candidate", "reason", "evidence"]
REQUIRED_ROUNDS = {
    "full": {"pass_1", "adversarial_pass", "final_reconcile"},
    "retest": {"pass_1", "adversarial_pass", "final_reconcile"},
    "incremental": {"final_reconcile"},
}


def _has_value(value) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict, tuple)):
        return bool(value)
    return True


def _normalize(value: str, aliases: dict[str, str]) -> str:
    return aliases.get(value, value)


def _check_fields(obj: dict, fields: list[str], prefix: str, errors: list[str]) -> None:
    for field in fields:
        if field not in obj or not _has_value(obj[field]):
            errors.append(f"{prefix}: missing or empty `{field}`")


def _is_non_negative_int(value) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _validate_audit_rounds(meta: dict, errors: list[str], warnings: list[str]) -> set[str]:
    mode = str(meta.get("mode", ""))
    audit_rounds = meta.get("audit_rounds")
    if not isinstance(audit_rounds, list) or not audit_rounds:
        errors.append("meta.audit_rounds: must be a non-empty array")
        return set()

    seen_rounds: set[str] = set()
    for index, audit_round in enumerate(audit_rounds):
        prefix = f"meta.audit_rounds[{index}]"
        if not isinstance(audit_round, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        _check_fields(audit_round, ROUND_FIELDS, prefix, errors)
        round_type = audit_round.get("round")
        if round_type not in ROUND_TYPES:
            errors.append(f"{prefix}.round: unsupported `{round_type}`")
        elif round_type in seen_rounds:
            errors.append(f"{prefix}.round: duplicate `{round_type}`")
        else:
            seen_rounds.add(round_type)
        for field in ("new_issue_count", "merged_issue_count", "rejected_candidate_count"):
            if field in audit_round and not _is_non_negative_int(audit_round.get(field)):
                errors.append(f"{prefix}.{field}: must be a non-negative integer")

    required_rounds = REQUIRED_ROUNDS.get(mode, set())
    missing_rounds = sorted(required_rounds - seen_rounds)
    if missing_rounds:
        errors.append(
            f"meta.audit_rounds: mode={mode} missing required round(s): {', '.join(missing_rounds)}"
        )
    if mode in {"full", "retest"}:
        adversarial = next(
            (item for item in audit_rounds if isinstance(item, dict) and item.get("round") == "adversarial_pass"),
            None,
        )
        if adversarial and not _has_value(adversarial.get("scope")):
            warnings.append("adversarial_pass: scope should name lifecycle/ID/payload/cross-entry checks")
    return seen_rounds


def _validate_discovery(meta: dict, issue_count: int, analytics_requirement_count: int, errors: list[str]) -> dict:
    discovery = meta.get("discovery")
    if not isinstance(discovery, dict):
        errors.append("meta.discovery: must be an object")
        return {}

    for field in DISCOVERY_INT_FIELDS:
        if field not in discovery or not _is_non_negative_int(discovery.get(field)):
            errors.append(f"meta.discovery.{field}: must be a non-negative integer")

    excluded = discovery.get("excluded_candidates")
    if not isinstance(excluded, list):
        errors.append("meta.discovery.excluded_candidates: must be an array")
        excluded = []
    for index, candidate in enumerate(excluded):
        prefix = f"meta.discovery.excluded_candidates[{index}]"
        if not isinstance(candidate, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        _check_fields(candidate, EXCLUDED_FIELDS, prefix, errors)

    if all(_is_non_negative_int(discovery.get(field)) for field in DISCOVERY_INT_FIELDS):
        initial = discovery["initial_issue_count"]
        final = discovery["final_issue_count"]
        added = discovery["added_root_causes"]
        merged = discovery["merged_count"]
        removed = discovery["removed_count"]
        if final != issue_count:
            errors.append(
                f"meta.discovery.final_issue_count={final} but issues array has {issue_count} entries"
            )
        reconciled = initial + added - merged - removed
        if reconciled != final:
            errors.append(
                "meta.discovery counts do not reconcile: "
                f"initial({initial}) + added({added}) - merged({merged}) - removed({removed}) "
                f"= {reconciled}, expected final({final})"
            )
        if analytics_requirement_count and discovery["event_matrix_rows"] < analytics_requirement_count:
            errors.append(
                "meta.discovery.event_matrix_rows is smaller than analytics requirements: "
                f"{discovery['event_matrix_rows']} < {analytics_requirement_count}"
            )

    return {
        "initial_issue_count": discovery.get("initial_issue_count"),
        "final_issue_count": discovery.get("final_issue_count"),
        "added_root_causes": discovery.get("added_root_causes"),
        "merged_count": discovery.get("merged_count"),
        "removed_count": discovery.get("removed_count"),
        "excluded_candidates": len(excluded),
    }


def validate(ledger: dict) -> tuple[list[str], list[str], dict]:
    errors: list[str] = []
    warnings: list[str] = []

    meta = ledger.get("meta")
    if not isinstance(meta, dict):
        return ["meta: missing object"], warnings, {}
    _check_fields(meta, META_FIELDS, "meta", errors)
    if meta.get("mode") not in {"full", "retest", "incremental"}:
        errors.append("meta.mode: must be full, retest, or incremental")
    audit_rounds = _validate_audit_rounds(meta, errors, warnings)
    scenario_coverage = meta.get("scenario_coverage")
    if not isinstance(scenario_coverage, dict):
        errors.append("meta.scenario_coverage: must be an object")
        scenario_coverage = {}
    else:
        for scenario in sorted(SCENARIO_KEYS):
            if not _has_value(scenario_coverage.get(scenario)):
                errors.append(f"meta.scenario_coverage: missing `{scenario}`")

    requirements = ledger.get("requirements") or ledger.get("items") or []
    if not isinstance(requirements, list) or not requirements:
        return errors + ["requirements: must be a non-empty array"], warnings, {}

    issues = ledger.get("issues") or []
    if not isinstance(issues, list):
        return errors + ["issues: must be an array"], warnings, {}

    issue_by_id: dict[str, dict] = {}
    for index, issue in enumerate(issues):
        prefix = f"issues[{index}]"
        if not isinstance(issue, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        _check_fields(issue, ISSUE_FIELDS, prefix, errors)
        issue_id = issue.get("id")
        if issue_id in issue_by_id:
            errors.append(f"{prefix}: duplicate issue id `{issue_id}`")
        elif isinstance(issue_id, str):
            issue_by_id[issue_id] = issue
        evidence_class = issue.get("evidence_class")
        if evidence_class and evidence_class not in EVIDENCE_CLASSES:
            errors.append(f"{prefix}.evidence_class: unsupported `{evidence_class}`")
        status = issue.get("regression_status")
        if status:
            status = _normalize(str(status), REGRESSION_ALIASES)
            if status not in REGRESSION_STATUSES:
                errors.append(f"{prefix}.regression_status: unsupported `{status}`")

    requirement_ids: set[str] = set()
    conclusion_counts: Counter[str] = Counter()
    referenced_issue_ids: set[str] = set()
    analytics_requirement_count = 0
    for index, item in enumerate(requirements):
        prefix = f"requirements[{index}]"
        if not isinstance(item, dict):
            errors.append(f"{prefix}: must be an object")
            continue
        _check_fields(item, COMMON_FIELDS, prefix, errors)
        item_id = item.get("id")
        if item_id in requirement_ids:
            errors.append(f"{prefix}: duplicate requirement id `{item_id}`")
        elif isinstance(item_id, str):
            requirement_ids.add(item_id)

        kind = item.get("kind")
        if kind and kind not in KINDS:
            errors.append(f"{prefix}.kind: unsupported `{kind}`")
        if kind == "analytics":
            analytics_requirement_count += 1
        scenarios = item.get("scenarios")
        if not isinstance(scenarios, list) or not scenarios:
            errors.append(f"{prefix}.scenarios: must be a non-empty array")
        else:
            for scenario in scenarios:
                if scenario not in SCENARIO_KEYS:
                    errors.append(f"{prefix}.scenarios: unknown `{scenario}`")
                elif scenario_coverage and not _has_value(scenario_coverage.get(scenario)):
                    errors.append(f"{prefix}.scenarios: `{scenario}` missing from meta.scenario_coverage")

        conclusion_raw = item.get("conclusion")
        conclusion = _normalize(str(conclusion_raw), CONCLUSION_ALIASES) if conclusion_raw else ""
        if conclusion and conclusion not in CONCLUSIONS:
            errors.append(f"{prefix}.conclusion: unsupported `{conclusion_raw}`")
        conclusion_counts[conclusion or "missing"] += 1

        if kind == "analytics":
            _check_fields(item, ANALYTICS_FIELDS, prefix, errors)
        else:
            for field in ("acceptance", "negative_cases"):
                if not _has_value(item.get(field)):
                    errors.append(f"{prefix}: missing or empty `{field}` for kind={kind}")

        if conclusion in {"defect", "partial"} and not _has_value(item.get("issue_ids")):
            errors.append(f"{prefix}: conclusion={conclusion} requires non-empty `issue_ids`")

        for issue_id in item.get("issue_ids") or []:
            referenced_issue_ids.add(str(issue_id))
            if str(issue_id) not in issue_by_id:
                errors.append(f"{prefix}: issue_id `{issue_id}` does not exist in issues")

        if conclusion == "compliant" and not _has_value(item.get("code_paths")):
            warnings.append(f"{prefix}: compliant without code_paths")

    for issue_id, issue in issue_by_id.items():
        for requirement_id in issue.get("requirement_ids") or []:
            if str(requirement_id) not in requirement_ids:
                errors.append(f"issues[{issue_id}]: requirement_id `{requirement_id}` does not exist")

    orphan_issues = sorted(set(issue_by_id) - referenced_issue_ids)
    if orphan_issues:
        warnings.append("issues not referenced by any requirement: " + ", ".join(orphan_issues))

    discovery_summary = _validate_discovery(meta, len(issues), analytics_requirement_count, errors)

    summary = {
        "requirements": len(requirements),
        "issues": len(issues),
        "conclusions": dict(sorted(conclusion_counts.items())),
        "orphan_issues": orphan_issues,
        "audit_rounds": sorted(audit_rounds),
        "discovery": discovery_summary,
    }
    return errors, warnings, summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Validate a tracking/requirement audit coverage ledger.")
    parser.add_argument("--ledger", required=True, help="path to the audit ledger JSON")
    parser.add_argument("--json", action="store_true", help="print a JSON summary")
    args = parser.parse_args(argv)

    path = Path(args.ledger)
    try:
        ledger = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:
        print(f"[fatal] ledger not found: {path}", file=sys.stderr)
        return 2
    except json.JSONDecodeError as exc:
        print(f"[fatal] invalid JSON in {path}: {exc}", file=sys.stderr)
        return 2

    if not isinstance(ledger, dict):
        print("[fatal] ledger root must be a JSON object", file=sys.stderr)
        return 2

    errors, warnings, summary = validate(ledger)
    if args.json:
        print(json.dumps({"errors": errors, "warnings": warnings, "summary": summary}, ensure_ascii=False, indent=2))
    else:
        print(f"ledger: {path}")
        print(f"requirements={summary.get('requirements', 0)} issues={summary.get('issues', 0)}")
        print("conclusions: " + json.dumps(summary.get("conclusions", {}), ensure_ascii=False))
        for warning in warnings:
            print(f"[warn] {warning}")
        for error in errors:
            print(f"[error] {error}")

    if errors:
        print("AUDIT_LEDGER_INCOMPLETE", file=sys.stderr)
        return 1
    print("AUDIT_LEDGER_OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
