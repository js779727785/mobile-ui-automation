#!/usr/bin/env python3
"""Spec-driven tracking gap audit against a configured log backend, scoped to one client version.

For each event x platform it reports whether the event is reported and whether every expected
private parameter (and enum value) is present, restricted to a specific `client_version`.

It uses an explicit external tracking adapter (log querying, private-param extraction,
requirement evaluation) and pages the window by calendar day because the backend caps a single
request at 100 rows.

Example:
  python3 skills/neotest-tracking-gap-audit/scripts/tracking_gap_audit.py \
      --env prod --version 1.2.3 --days 7 \
      --spec skills/neotest-tracking-gap-audit/assets/spec.example.json \
      --out /tmp/tracking_gap_prod_1.2.3.json

Set TRACKING_AUDIT_MODULE to the external adapter module and TRACKING_SLS_SCRIPT to the external
query helper path. Configure TRACKING_SLS_PROJECT and TRACKING_SLS_LOGSTORE_TEST /
TRACKING_SLS_LOGSTORE_PROD or expose equivalent adapter defaults. Missing configuration fails
clearly instead of falling back to a fixed internal dependency.
"""
from __future__ import annotations

import argparse
import importlib
import json
import os
import subprocess
import sys
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path

ADAPTER_MODULE = os.environ.get("TRACKING_AUDIT_MODULE", "").strip()
if ADAPTER_MODULE:
    try:
        tc = importlib.import_module(ADAPTER_MODULE)
        ADAPTER_ERROR = None
    except Exception as exc:  # pragma: no cover - import guard
        tc = None
        ADAPTER_ERROR = exc
else:
    tc = None
    ADAPTER_ERROR = RuntimeError("TRACKING_AUDIT_MODULE is not configured")

SLS_SCRIPT_VALUE = os.environ.get("TRACKING_SLS_SCRIPT", "").strip()
FIELDS = "event,event_info,event_extra,time,app_package,environment,user_id,platform,os_name,client_version,__time__"
DEFAULT_PLATFORMS = ("Android", "iOS")


def _adapter():
    if tc is None:
        raise RuntimeError(
            f"tracking adapter is unavailable ({ADAPTER_MODULE or 'TRACKING_AUDIT_MODULE'!r}): "
            f"{ADAPTER_ERROR}. "
            "Install the adapter package or set TRACKING_AUDIT_MODULE."
        )
    return tc


def _sls_script() -> Path:
    raw = SLS_SCRIPT_VALUE
    if not raw and tc is not None:
        raw = str(getattr(tc, "SLS_SCRIPT", "") or "").strip()
    if not raw:
        raise RuntimeError(
            "TRACKING_SLS_SCRIPT is not configured; set it to the external log query helper path"
        )
    path = Path(raw).expanduser()
    if not path.is_file():
        raise RuntimeError(f"external log query helper not found: {path}")
    return path


def _sls_search(env: str, query: str, from_dt: str, to_dt: str, lines: int = 100):
    adapter = _adapter()
    script = _sls_script()
    project = os.environ.get("TRACKING_SLS_PROJECT") or getattr(adapter, "DEFAULT_PROJECT", "")
    if not project:
        raise RuntimeError("TRACKING_SLS_PROJECT is not configured")
    logstore = (
        os.environ.get(f"TRACKING_SLS_LOGSTORE_{env.upper()}")
        or (getattr(adapter, "LOGSTORE_BY_ENV", {}) or {}).get(env)
    )
    if not logstore:
        raise RuntimeError(f"TRACKING_SLS_LOGSTORE_{env.upper()} is not configured")
    python_executable = (
        adapter.python_executable() if callable(getattr(adapter, "python_executable", None)) else sys.executable
    )
    cmd = [
        python_executable, str(script), "search",
        project, logstore, query,
        "--from", from_dt, "--to", to_dt, "-n", str(lines), "-f", FIELDS,
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True)
    if proc.returncode != 0:
        raise RuntimeError(proc.stderr.strip() or proc.stdout.strip())
    rows = []
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            rows.append(json.loads(line))
        except json.JSONDecodeError:
            continue
    return rows


def _matches(row, event: str, platform: str, version: str) -> bool:
    adapter = _adapter()
    return (
        str(row.get("event")) == event
        and str(row.get("client_version")) == version
        and adapter.filter_logs_by_platform([row], platform)
    )


def _collect_all(env: str, version: str, days: int, spec: dict, platforms, concurrency: int):
    """Page SLS by calendar day for every event x platform, concurrently. Returns {(event, platform): logs}."""
    today = date.today()
    stamps = [(today - timedelta(days=offset)).strftime("%Y-%m-%d") for offset in range(days)]
    logs_by: dict = defaultdict(list)
    with ThreadPoolExecutor(max_workers=max(1, concurrency)) as ex:
        futures = {}
        for item in spec["events"]:
            event = item["event"]
            for platform in platforms:
                query = f'"{event}" and "{platform}" and "{version}"'
                for stamp in stamps:
                    futures[(event, platform, stamp)] = ex.submit(
                        _sls_search, env, query, f"{stamp} 00:00", f"{stamp} 23:59"
                    )
        for (event, platform, _stamp), fut in futures.items():
            for row in fut.result():
                if _matches(row, event, platform, version):
                    logs_by[(event, platform)].append(row)
    return logs_by


def _observed(logs, keys):
    adapter = _adapter()
    present: Counter = Counter()
    nonempty: Counter = Counter()
    dist: dict = defaultdict(Counter)
    for row in logs:
        src = adapter.collect_private_param_sources(row)
        for key in keys:
            if key not in src:
                continue
            present[key] += 1
            value = str(src[key])
            if value != "":
                nonempty[key] += 1
            dist[key][value[:40]] += 1
    return present, nonempty, dist


def _evaluate_params(event: str, logs, params: dict):
    if not params:
        return [], []
    adapter = _adapter()
    requirement = adapter.TrackingRequirement(
        sheet="", row_number=0, trigger="", module="", page="", element="", action="",
        event=event, private_params=params,
    )
    evaluated = adapter.evaluate_requirement(requirement, logs)
    return evaluated.missing, evaluated.covered


def audit(env: str, version: str, days: int, spec: dict, platforms, concurrency: int = 8):
    logs_by = _collect_all(env, version, days, spec, platforms, concurrency)
    results = []
    for item in spec["events"]:
        event = item["event"]
        public_params = {k: list(v) for k, v in (item.get("public_params") or {}).items()}
        private_params = {k: list(v) for k, v in (item.get("params") or {}).items()}
        all_params = {**public_params, **private_params}
        for platform in platforms:
            logs = logs_by.get((event, platform), [])
            present, nonempty, dist = _observed(logs, list(all_params))
            if logs:
                missing_public, covered_public = _evaluate_params(event, logs, public_params)
                missing_private, covered_private = _evaluate_params(event, logs, private_params)
                missing = missing_public + missing_private
                covered = covered_public + covered_private
                status = "PASS" if not missing else "PARTIAL"
            else:
                status, missing, covered = "MISSING", ["event"], []
                missing_public, covered_public = [], []
                missing_private, covered_private = [], []
            results.append({
                "group": item.get("group", ""),
                "event": event,
                "platform": platform,
                "version": version,
                "samples": len(logs),
                "status": status,
                "missing": missing,
                "covered": covered,
                "trigger": item.get("trigger", ""),
                "dedup": item.get("dedup", ""),
                "missing_public": missing_public,
                "missing_private": missing_private,
                "covered_public": covered_public,
                "covered_private": covered_private,
                "present": dict(present),
                "nonempty": dict(nonempty),
                "observed": {k: dict(c.most_common(10)) for k, c in dist.items()},
            })
    return results


def _summary(results) -> str:
    by_event: dict = defaultdict(dict)
    order = []
    for r in results:
        if r["event"] not in by_event:
            order.append(r["event"])
        by_event[r["event"]][r["platform"]] = r
    lines = []
    for event in order:
        per = by_event[event]
        cells = [f"{p}={per[p]['status']}" if p in per else f"{p}=NA" for p in DEFAULT_PLATFORMS]
        lines.append(f"{event}: " + "  ".join(cells))
    return "\n".join(lines)


def main(argv=None) -> None:
    ap = argparse.ArgumentParser(description="SLS tracking gap audit scoped to one client_version.")
    ap.add_argument("--env", choices=["test", "prod"], default="test")
    ap.add_argument("--version", required=True, help="target client_version, e.g. 1.2.3")
    ap.add_argument("--days", type=int, default=7, help="calendar days to page over (default 7)")
    ap.add_argument("--platforms", default=",".join(DEFAULT_PLATFORMS), help="comma-separated, default Android,iOS")
    ap.add_argument("--concurrency", type=int, default=8, help="max concurrent SLS queries (default 8)")
    ap.add_argument("--spec", required=True, help="JSON spec: {events:[{event,group?,trigger?,dedup?,public_params?:{key:[enum]},params:{key:[enum]}}]}")
    ap.add_argument("--out", help="write JSON report to this path")
    args = ap.parse_args(argv)

    try:
        _adapter()
        _sls_script()
    except RuntimeError as exc:
        sys.exit(f"[fatal] {exc}")

    spec = json.loads(Path(args.spec).read_text(encoding="utf-8"))
    platforms = [p.strip() for p in args.platforms.split(",") if p.strip()]
    results = audit(args.env, args.version, args.days, spec, platforms, args.concurrency)

    for r in results:
        miss = f" missing={','.join(r['missing'])}" if r["missing"] else ""
        print(f"[{r['status']:7}] {r['platform']:7} {r['event']:38} n={r['samples']:4}{miss}")
        for key, vals in r["observed"].items():
            print(f"          {key}: present={r['present'].get(key, 0)}/{r['samples']} observed={vals}")
    print("\n=== summary ===")
    print(_summary(results))

    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_text(json.dumps(results, ensure_ascii=False, indent=2), encoding="utf-8")
        print(f"\njson report: {out}")


if __name__ == "__main__":
    main()
