#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BOOTSTRAP="$ROOT/skills/mobile-ui-automation/scripts/bootstrap-macos.sh"
DOCTOR="$ROOT/skills/mobile-ui-automation/scripts/doctor.sh"
INSTALL_SKILLS="$ROOT/scripts/install-skills.sh"

SKILLS_ONLY=0
BOOTSTRAP_ONLY=0
CHECK_ONLY=0
DRY_RUN=0
BOOTSTRAP_ARGS=()
SKILL_ARGS=()

usage() {
  cat <<'EOF'
One-command setup for this repository (macOS recommended for iOS automation).

Usage:
  ./install.sh [options]

Default:
  1. Install/verify Android + iOS prerequisites
  2. Install Codex skills into ${CODEX_HOME:-~/.codex}/skills
  3. Run environment doctor

Options:
  --skills-only      Only install Codex skills (and run doctor)
  --bootstrap-only   Only install/verify dependencies
  --check            Only run environment doctor (no changes)
  --dry-run          Print bootstrap/install actions without executing them
  --android-only     Bootstrap Android prerequisites only
  --ios-only         Bootstrap iOS prerequisites only
  --force            Replace existing Codex skills after backup
  --link             Symlink installed Codex skills to this repo
  --dest <dir>       Custom skills destination (passed to install-skills.sh)
  -h, --help         Show this help

Examples:
  ./install.sh
  ./install.sh --check
  ./install.sh --skills-only --link
  ./install.sh --ios-only --dry-run
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --skills-only) SKILLS_ONLY=1; shift ;;
    --bootstrap-only) BOOTSTRAP_ONLY=1; shift ;;
    --check) CHECK_ONLY=1; shift ;;
    --dry-run) DRY_RUN=1; BOOTSTRAP_ARGS+=("--dry-run"); SKILL_ARGS+=("--dry-run"); shift ;;
    --android-only|--ios-only)
      BOOTSTRAP_ARGS+=("$1")
      shift
      ;;
    --force) SKILL_ARGS+=("--force"); shift ;;
    --link) SKILL_ARGS+=("--link"); shift ;;
    --dest)
      [[ $# -ge 2 ]] || { echo "--dest requires a path" >&2; exit 2; }
      SKILL_ARGS+=("--dest" "$2")
      shift 2
      ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if (( CHECK_ONLY == 1 )); then
  exec "$DOCTOR"
fi

if (( SKILLS_ONLY == 1 && BOOTSTRAP_ONLY == 1 )); then
  echo "Cannot combine --skills-only and --bootstrap-only." >&2
  exit 2
fi

if (( SKILLS_ONLY == 0 )); then
  echo "== Step 1/3: Bootstrap dependencies =="
  if (( ${#BOOTSTRAP_ARGS[@]} > 0 )); then
    "$BOOTSTRAP" "${BOOTSTRAP_ARGS[@]}"
  else
    "$BOOTSTRAP"
  fi
fi

if (( BOOTSTRAP_ONLY == 0 )); then
  echo
  echo "== Step 2/3: Install Codex skills =="
  if (( ${#SKILL_ARGS[@]} > 0 )); then
    "$INSTALL_SKILLS" "${SKILL_ARGS[@]}"
  else
    "$INSTALL_SKILLS"
  fi
fi

if (( DRY_RUN == 0 )); then
  echo
  echo "== Step 3/3: Environment doctor =="
  "$DOCTOR"
fi
