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
from urllib.parse import urlparse

skip_dirs = {".git", "__pycache__", ".backup", ".pytest_cache", "node_modules"}
allowed_email_domains = {
    "example.com",
    "example.org",
    "example.net",
    "users.noreply.github.com",
    "github.com",
}
allowed_url_hosts = {
    "github.com",
    "api.github.com",
    "docs.github.com",
    "raw.githubusercontent.com",
    "gist.github.com",
    "www.apple.com",
    "support.apple.com",
    "developer.apple.com",
    "developer.android.com",
    "support.google.com",
    "play.google.com",
    "appium.io",
    "nodejs.org",
    "brew.sh",
    "example.com",
    "example.org",
    "example.net",
    "www.example.com",
    "open.feishu.cn",
    "www.feishu.cn",
    "help.figma.com",
}
allowed_url_suffixes = (
    ".github.com",
    ".githubusercontent.com",
    ".example.com",
    ".example.org",
    ".example.net",
)

# Keep trigger literals split so this validator does not match itself.
local_path_re = re.compile(
    r"(?<![A-Za-z0-9._/-])/" + r"(?:" + "Us" + "ers|" + "ho" + "me)/[^/\\s`\"'<>)]+"
)
url_re = re.compile(r"https?://[^\s<>\"'`)\]}]+", re.IGNORECASE)
uuid_re = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-"
    r"[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
feishu_id_re = re.compile(
    r"\b(?:oc|ou|on|om)_[A-Za-z0-9]{16,}\b|\b(?:doxcn|doccn)[A-Za-z0-9]{16,}\b",
    re.IGNORECASE,
)
issue_key_re = re.compile(r"\b[A-Z][A-Z0-9]{3,}-\d+\b")
verification_code_re = re.compile(
    r"((?:验证码|verification\s+code|verification_code|otp)[^\n]{0,40}?)\b(\d{4,8})\b",
    re.IGNORECASE,
)
secret_assignment_re = re.compile(
    r"(?i)\b(?:PLANE_API_TOKEN|API_TOKEN|ACCESS_TOKEN|SECRET_KEY|PASSWORD|PASSWD)\b"
    r"\s*=\s*([^\s<][^\s]{7,})"
)
tech_key_allowlist = {"UTF-8", "UTF-16", "SHA-1", "SHA-256", "HTTP-2", "TLS-1", "ISO-8601"}

patterns = [
    ("token", re.compile(r"(?:ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|AKIA[0-9A-Z]{16})")),
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("api_secret_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("email", re.compile(r"[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})")),
    ("local_path", local_path_re),
    ("url", url_re),
    ("uuid", uuid_re),
    ("feishu_id", feishu_id_re),
    ("issue_key", issue_key_re),
    ("verification_code", verification_code_re),
    ("secret_assignment", secret_assignment_re),
]

denylist_path = os.environ.get("SKILL_SYNC_DENYLIST", "")
if not denylist_path:
    codex_home = os.environ.get("CODEX_HOME", os.path.join(os.path.expanduser("~"), ".codex"))
    denylist_path = os.path.join(codex_home, "private", "skill-sync-denylist.txt")
denylist_terms = []
if os.path.isfile(denylist_path):
    with open(denylist_path, "r", encoding="utf-8", errors="ignore") as dl:
        for raw in dl:
            term = raw.split("=>", 1)[0].strip()
            if term and not term.startswith("#") and len(term) >= 3:
                case_sensitive = term.startswith("case:")
                if case_sensitive:
                    term = term[5:].strip()
                if len(term) >= 3:
                    denylist_terms.append((term, case_sensitive))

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
                            elif label == "url":
                                url = match.group(0)
                                if any(ch in url for ch in "<>{}"):
                                    continue
                                parsed = urlparse(url)
                                host = (parsed.hostname or "").lower()
                                if not host or host in {"127.0.0.1", "localhost"}:
                                    continue
                                if host in allowed_url_hosts or host.endswith(allowed_url_suffixes):
                                    continue
                            elif label == "issue_key" and match.group(0) in tech_key_allowlist:
                                continue
                            elif label == "secret_assignment":
                                value = match.group(1)
                                if value.startswith(("$", "{{", "<")) or value.lower() in {"unset", "none", "example"}:
                                    continue
                            findings.append("{}:{}: {} match in {}".format(path, lineno, label, name))
                    lowered = line.casefold()
                    if any(
                        (term in line) if case_sensitive else (term.casefold() in lowered)
                        for term, case_sensitive in denylist_terms
                    ):
                        findings.append("{}:{}: private_denylist match in {}".format(path, lineno, name))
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
  fail "possible credential, private URL/ID, email, or local path found"
fi

if git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
  while IFS= read -r artifact; do
    [[ -n "$artifact" ]] || continue
    case "$artifact" in
      *.env.example|*.example.env|*.example.json|*.example.md) continue ;;
      *.env|*.env.*|*.pem|*.key|*.p8|*.p12|*.mobileprovision|*.mobileconfig|*.cer|*/token|token|*.png|*.jpg|*.jpeg|*.gif|*.webp|*.heic|*.tiff|*.bmp|*.mp4|*.mov|*.mkv|*__pycache__*|*.pyc|*.pyo|*.log)
        fail "sensitive or generated artifact would be committed: $artifact"
        ;;
    esac
  done < <(git ls-files --cached --others --exclude-standard)
fi

if (( failures > 0 )); then
  echo
  echo "Validation failed: $failures issue(s)"
  exit 1
fi

echo
echo "Validation passed."
