#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
HELPER="$ROOT/scripts/sync_codex_skills.py"

usage() {
  cat <<'EOF'
Sync selected Codex skills into this public repository with sanitization.

Usage:
  sync-codex-skills.sh [--check | --dry-run | --apply | --stage <dir>] [options]

Options:
  --source <dir>   Source Codex skills directory (default: ${CODEX_HOME:-~/.codex}/skills)
  --dest <dir>     Destination skills directory (default: <repo>/skills)
  --only <name>    Sync only one skill (repeatable or comma-separated)
  --denylist <f>   Private denylist file; never stored in this repository
  --check          Read-only check; exits 1 when the repo differs or is blocked
  --dry-run        Read-only plan; exits 1 only for hard blockers
  --stage <dir>    Write sanitized review copies outside the repo; do not modify repo
  --apply          Write new/unchanged sanitized skills, then validate
  --force          With --apply, allow overwriting existing repository files after review

Default behavior is --check.

The helper strips emails, local user paths, private codes, non-public URLs,
issue keys, UUIDs, and terms configured in your local private denylist.
Binary files and private-looking paths are skipped. Hard secrets and files with
sensitive markers remaining after sanitization are blocked.

Default sync covers the 6 workflow skills:
  remaining-issues-report, feishu-bugs-to-plane,
  audit-requirement-implementation, neotest-tracking-gap-audit,
  plane-bug-check, plane-bug-retest-automation

Use --only for a platform skill:
  --only mobile-ui-automation
  --only android-real-device-testing
  --only ios-real-device-testing

The private denylist is local-only and must never be committed or echoed.
EOF
}

if [[ "${1:-}" == "-h" || "${1:-}" == "--help" ]]; then
  usage
  exit 0
fi

mode="check"
for arg in "$@"; do
  case "$arg" in
    --apply) mode="apply" ;;
    --check) mode="check" ;;
    --dry-run) mode="dry-run" ;;
  --stage) mode="stage" ;;
  esac
done

set +e
python3 "$HELPER" "$@"
status=$?
set -e

if (( status != 0 )); then
  exit "$status"
fi

if [[ "$mode" == "apply" ]]; then
  "$ROOT/scripts/validate-repo.sh"
fi
