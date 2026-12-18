#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

failures=0

fail() {
  echo "[FAIL] $*"
  failures=$((failures + 1))
}

ok() {
  echo "[OK] $*"
}

while IFS= read -r file; do
  if bash -n "$file"; then
    ok "bash syntax: $file"
  else
    fail "bash syntax: $file"
  fi
done < <(find . -path './.git' -prune -o -name '*.sh' -type f -print | sort)

while IFS= read -r file; do
  if python3 -m py_compile "$file"; then
    ok "python syntax: $file"
  else
    fail "python syntax: $file"
  fi
done < <(find . -path './.git' -prune -o -name '*.py' -type f -print | sort)

while IFS= read -r file; do
  if python3 -m json.tool "$file" >/dev/null; then
    ok "json: $file"
  else
    fail "json: $file"
  fi
done < <(find . -path './.git' -prune -o -name '*.json' -type f -print | sort)

for skill in skills/*/SKILL.md; do
  [[ -f "$skill" ]] || continue
  if ! sed -n '1,12p' "$skill" | grep -q '^name:' || ! sed -n '1,12p' "$skill" | grep -q '^description:'; then
    fail "skill frontmatter: $skill"
    continue
  fi
  if [[ -f "$HOME/.codex/skills/.system/skill-creator/scripts/quick_validate.py" ]]; then
    if python3 "$HOME/.codex/skills/.system/skill-creator/scripts/quick_validate.py" "$(dirname "$skill")" >/dev/null; then
      ok "skill validation: $skill"
    else
      fail "skill validation: $skill"
    fi
  else
    ok "skill frontmatter: $skill"
  fi
done

if python3 - <<'PY'
import os
import re
import sys

skip_dirs = {".git", "__pycache__", ".backup"}
allowed_email_domains = {"example.com", "example.org", "users.noreply.github.com"}
patterns = [
    ("token", re.compile(r"(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")),
]
findings = []
for root, dirs, files in os.walk("."):
    dirs[:] = [d for d in dirs if d not in skip_dirs]
    for name in files:
        path = os.path.join(root, name)
        try:
            with open(path, "r", encoding="utf-8", errors="ignore") as fh:
                for lineno, line in enumerate(fh, 1):
                    for label, pattern in patterns:
                        for match in pattern.finditer(line):
                            if label == "email":
                                domain = match.group(1).lower()
                                if domain in allowed_email_domains or match.group(0).lower() == "git@github.com":
                                    continue
                            findings.append("{}:{}: {} match in {}".format(path, lineno, label, name))
        except OSError:
            continue
if findings:
    for item in findings[:50]:
        print(item, file=sys.stderr)
    sys.exit(1)
sys.exit(0)
PY
then
  ok "credential/email scan clean"
else
  fail "possible credential or non-example email found"
fi

if (( failures > 0 )); then
  echo
  echo "Validation failed: $failures issue(s)"
  exit 1
fi

echo
echo "Validation passed."
