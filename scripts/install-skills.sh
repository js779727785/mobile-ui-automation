#!/usr/bin/env bash
set -euo pipefail

DEST="${CODEX_HOME:-$HOME/.codex}/skills"
USE_LINK=0
FORCE=0
DRY_RUN=0

usage() {
  cat <<'EOF'
Install the Codex skills from this repository into the Codex skills directory.

Usage:
  install-skills.sh [options]

Options:
  --dest <dir>   Target skills directory (default: ${CODEX_HOME:-~/.codex}/skills)
  --link         Symlink each skill to this repository instead of copying
  --copy         Copy skills (default)
  --force        Replace existing skills after backing them up to <dest>/.backup/
  --dry-run      Show what would be installed without changing files
  -h, --help     Show this help

Existing skills are skipped by default to avoid overwriting local customizations.
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --dest)
      [[ $# -ge 2 ]] || { echo "--dest requires a path" >&2; exit 2; }
      DEST="$2"
      shift 2
      ;;
    --link) USE_LINK=1; shift ;;
    --copy) USE_LINK=0; shift ;;
    --force) FORCE=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$ROOT/skills"

if [[ ! -d "$SRC" ]]; then
  echo "Skills directory not found: $SRC" >&2
  exit 1
fi

if (( DRY_RUN == 0 )); then
  mkdir -p "$DEST"
fi

installed=0
skipped=0
backed_up=0
timestamp="$(date +%Y%m%d-%H%M%S)"

for src in "$SRC"/*; do
  [[ -d "$src" && -f "$src/SKILL.md" ]] || continue
  name="$(basename "$src")"
  dest="$DEST/$name"

  if [[ -e "$dest" || -L "$dest" ]]; then
    if (( USE_LINK == 1 )) && [[ -L "$dest" ]] && [[ "$(readlink "$dest")" == "$src" ]]; then
      echo "[SKIP] $name already linked to $src"
      skipped=$((skipped + 1))
      continue
    fi
    if (( FORCE == 0 )); then
      echo "[SKIP] $name exists at $dest (use --force to back up and replace)"
      skipped=$((skipped + 1))
      continue
    fi
    backup_dir="$DEST/.backup"
    backup_path="$backup_dir/${name}-${timestamp}"
    if (( DRY_RUN == 1 )); then
      echo "[DRY-RUN] would back up $dest -> $backup_path"
    else
      mkdir -p "$backup_dir"
      mv "$dest" "$backup_path"
      echo "[BACKUP] $dest -> $backup_path"
    fi
    backed_up=$((backed_up + 1))
  fi

  if (( DRY_RUN == 1 )); then
    if (( USE_LINK == 1 )); then
      echo "[DRY-RUN] would symlink $dest -> $src"
    else
      echo "[DRY-RUN] would copy $src -> $dest"
    fi
    installed=$((installed + 1))
    continue
  fi

  if (( USE_LINK == 1 )); then
    ln -s "$src" "$dest"
    echo "[LINK] $dest -> $src"
  else
    cp -R "$src" "$dest"
    echo "[COPY] $src -> $dest"
  fi
  installed=$((installed + 1))
done

echo
echo "Destination: $DEST"
echo "Installed: $installed, skipped: $skipped, backed up: $backed_up"
echo "Start a new Codex chat (or reload skills) so the installed skills are discovered."
