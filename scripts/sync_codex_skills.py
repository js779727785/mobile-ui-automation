#!/usr/bin/env python3
"""Export selected Codex skills into this repository with public-safe sanitization.

The repository is public. This helper copies only the whitelisted core skills,
redacts common sensitive values, skips binaries and private-looking files, and
blocks hard secrets before anything can be written.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import sys
import tempfile
from pathlib import Path
from urllib.parse import urlparse

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DEST = REPO_ROOT / "skills"

CORE_SKILLS = (
    "mobile-ui-automation",
    "android-real-device-testing",
    "ios-real-device-testing",
    "remaining-issues-report",
    "feishu-bugs-to-plane",
    "audit-requirement-implementation",
    "neotest-tracking-gap-audit",
    "plane-bug-check",
    "plane-bug-retest-automation",
)

DEFAULT_SYNC_SKILLS = (
    "remaining-issues-report",
    "feishu-bugs-to-plane",
    "audit-requirement-implementation",
    "neotest-tracking-gap-audit",
    "plane-bug-check",
    "plane-bug-retest-automation",
)

SKIP_DIR_NAMES = {".git", "__pycache__", ".backup", "node_modules", ".pytest_cache"}
SKIP_FILE_NAMES = {".DS_Store"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".bak"}

ALLOWED_URL_HOSTS = {
    "github.com",
    "api.github.com",
    "docs.github.com",
    "raw.githubusercontent.com",
    "gist.github.com",
    "www.apple.com",
    "support.apple.com",
    "developer.apple.com",
    "developer.android.com",
    "appium.io",
    "nodejs.org",
    "brew.sh",
    "example.com",
    "example.org",
    "example.net",
    "www.example.com",
    "open.feishu.cn",
    "www.feishu.cn",
}

ALLOWED_EMAIL_DOMAINS = {
    "example.com",
    "example.org",
    "example.net",
    "users.noreply.github.com",
    "github.com",
}

HARD_SECRET_PATTERNS = (
    ("private_key", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
    ("github_token", re.compile(r"\b(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{20,}\b")),
    ("github_pat", re.compile(r"\bgithub_pat_[A-Za-z0-9_]{20,}\b")),
    ("aws_access_key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("slack_token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}")),
    ("jwt", re.compile(r"\beyJ[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\.[A-Za-z0-9_-]{10,}\b")),
    ("api_secret_key", re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b")),
    ("google_api_key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
)

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@([A-Za-z0-9.-]+\.[A-Za-z]{2,})\b")
HOME_PATH_RE = re.compile(r"(?<![A-Za-z0-9._/-])/(?:Users|home)/[^/\s`\"'<>)]+")
ISSUE_KEY_RE = re.compile(r"\b[A-Z][A-Z0-9]{3,}-\d+\b")
UUID_RE = re.compile(
    r"\b[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}\b"
)
FEISHU_ID_RE = re.compile(
    r"\b(?:oc|ou|on|om)_[A-Za-z0-9]{16,}\b|\b(?:doxcn|doccn)[A-Za-z0-9]{16,}\b",
    re.IGNORECASE,
)
VERIFICATION_CODE_RE = re.compile(
    r"((?:验证码|verification\s+code|verification_code|otp)[^\n]{0,40}?)\b(\d{4,8})\b",
    re.IGNORECASE,
)
ISO_DATE_RE = re.compile(
    r"\b20\d{2}-\d{2}-\d{2}(?:[T ]\d{2}:\d{2}(?::\d{2})?(?:\.\d+)?(?:Z|[+-]\d{2}:?\d{2})?)?\b"
)
SECRET_ASSIGNMENT_RE = re.compile(
    r"(?i)\b(?:PLANE_API_TOKEN|API_TOKEN|ACCESS_TOKEN|SECRET_KEY|PASSWORD|PASSWD)\b"
    r"\s*=\s*([^\s<][^\s]{7,})"
)
URL_RE = re.compile(r"https?://[^\s<>\"'`)\]}]+", re.IGNORECASE)
TECH_KEY_ALLOWLIST = {"UTF-8", "UTF-16", "SHA-1", "SHA-256", "HTTP-2", "TLS-1", "ISO-8601"}

RUNTIME_MARKER = "## 运行时输入（缺失先询问用户）"
RUNTIME_BLOCK = """## 运行时输入（缺失先询问用户）

执行前先检查本次所需参数；缺少且会影响结果时，一次性向用户询问，不自行猜测或沿用旧值：

- 目标产品/项目、测试环境 URL、App 包名或 Bundle ID、设备序列号/UDID；
- PRD、UI 原型或测试用例来源，测试范围与跳过项；
- 登录方式、测试账号与验证码/密码（只在当次对话使用，不写入仓库、报告或记忆）；
- Plane 的 base URL、workspace、project ID、issue prefix、token/token 文件、当前用户邮箱、状态名、负责人及自定义字段；
- 仓库清单与分支映射（用户指定优先；未指定时先确认 test/dev/prod 分支）。

非敏感本地配置可放在 `${CODEX_HOME:-~/.codex}/plane/config.env`（`chmod 600`）；token 只放在 `${CODEX_HOME:-~/.codex}/plane/token` 或当次环境变量。仓库只保留 `.example` 模板。
"""


def load_denylist(path_value: str | None = None) -> list[tuple[str, str, bool]]:
    path: Path | None = None
    if path_value:
        path = Path(path_value).expanduser()
    else:
        env_path = os.environ.get("SKILL_SYNC_DENYLIST")
        if env_path:
            path = Path(env_path).expanduser()
        else:
            codex_home = Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser()
            candidate = codex_home / "private" / "skill-sync-denylist.txt"
            if candidate.exists():
                path = candidate
    if path is None or not path.exists():
        return []

    entries: list[tuple[str, str, bool]] = []
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if "=>" in line:
            term, replacement = line.split("=>", 1)
            term, replacement = term.strip(), replacement.strip()
        else:
            term, replacement = line, "<REDACTED>"
        case_sensitive = term.startswith("case:")
        if case_sensitive:
            term = term[5:].strip()
        if term:
            entries.append((term, replacement, case_sensitive))
    entries.sort(key=lambda item: len(item[0]), reverse=True)
    return entries


def redact_path(rel_path: Path, denylist: list[tuple[str, str, bool]]) -> str:
    text = rel_path.as_posix()
    for term, replacement, case_sensitive in denylist:
        if len(term) >= 3:
            flags = 0 if case_sensitive else re.IGNORECASE
            text = re.sub(re.escape(term), lambda _match, value=replacement: value, text, flags=flags)
    return text


def find_hard_secrets(text: str) -> list[str]:
    found = [label for label, pattern in HARD_SECRET_PATTERNS if pattern.search(text)]
    for match in SECRET_ASSIGNMENT_RE.finditer(text):
        value = match.group(1).strip().strip("'\"")
        if value.startswith(("$", "{{", "<")) or value.lower() in {"unset", "none", "example"}:
            continue
        found.append("secret_assignment")
        break
    return found


def replace_email(match: re.Match[str]) -> str:
    domain = match.group(1).lower()
    if domain in ALLOWED_EMAIL_DOMAINS:
        return match.group(0)
    return "<EMAIL>"


def replace_url(match: re.Match[str]) -> str:
    url = match.group(0)
    if any(char in url for char in "<>{}"):
        return url
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if not host:
        return url
    if host in {"127.0.0.1", "localhost"}:
        return url
    if host in ALLOWED_URL_HOSTS or host.endswith(".github.com") or host.endswith(".example.com"):
        return url
    if "feishu" in host or "larksuite" in host:
        return "<FEISHU_URL>"
    if "figma.com" in host:
        return "<FIGMA_URL>"
    return "<URL>"


def replace_issue_key(match: re.Match[str]) -> str:
    if match.group(0) in TECH_KEY_ALLOWLIST:
        return match.group(0)
    return "<ISSUE_PREFIX>-xxx"


def sanitize_text(text: str, denylist: list[tuple[str, str, bool]]) -> str:
    text = EMAIL_RE.sub(replace_email, text)
    text = HOME_PATH_RE.sub("~", text)
    text = VERIFICATION_CODE_RE.sub(lambda m: m.group(1) + "<VERIFICATION_CODE>", text)
    text = ISO_DATE_RE.sub("<DATE>", text)
    text = ISSUE_KEY_RE.sub(replace_issue_key, text)
    text = UUID_RE.sub("<UUID>", text)
    text = FEISHU_ID_RE.sub("<FEISHU_ID>", text)
    text = URL_RE.sub(replace_url, text)
    for term, replacement, case_sensitive in denylist:
        flags = 0 if case_sensitive else re.IGNORECASE
        text = re.sub(re.escape(term), lambda _match, value=replacement: value, text, flags=flags)
    return text


def find_residual_markers(text: str) -> list[str]:
    found: set[str] = set()
    for match in EMAIL_RE.finditer(text):
        if match.group(1).lower() not in ALLOWED_EMAIL_DOMAINS and match.group(0).lower() != "git@github.com":
            found.add("email")
    for match in URL_RE.finditer(text):
        url = match.group(0)
        if any(char in url for char in "<>{}"):
            continue
        parsed = urlparse(url)
        host = (parsed.hostname or "").lower()
        if not host or host in {"127.0.0.1", "localhost"}:
            continue
        if host not in ALLOWED_URL_HOSTS and not host.endswith((".github.com", ".githubusercontent.com", ".example.com", ".example.org", ".example.net")):
            found.add("url")
    if HOME_PATH_RE.search(text):
        found.add("local_path")
    if UUID_RE.search(text):
        found.add("uuid")
    if FEISHU_ID_RE.search(text):
        found.add("feishu_id")
    for match in ISSUE_KEY_RE.finditer(text):
        if match.group(0) not in TECH_KEY_ALLOWLIST:
            found.add("issue_key")
    if VERIFICATION_CODE_RE.search(text):
        found.add("verification_code")
    return sorted(found)


def inject_runtime_contract(text: str) -> str:
    if RUNTIME_MARKER in text:
        return text
    lines = text.splitlines(keepends=True)
    start = 0
    if lines and lines[0].strip() == "---":
        for index in range(1, len(lines)):
            if lines[index].strip() == "---":
                start = index + 1
                break
    insert_at = len(lines)
    for index in range(start, len(lines)):
        if lines[index].startswith("## "):
            insert_at = index
            break
    block = "\n" + RUNTIME_BLOCK.rstrip() + "\n\n"
    return "".join(lines[:insert_at]) + block + "".join(lines[insert_at:])


def should_skip_rel(rel: Path, denylist: list[tuple[str, str, bool]]) -> str | None:
    if any(part in SKIP_DIR_NAMES for part in rel.parts):
        return "skip_dir"
    if rel.name in SKIP_FILE_NAMES or rel.suffix.lower() in SKIP_SUFFIXES:
        return "skip_file"
    rel_text = rel.as_posix()
    for term, _replacement, case_sensitive in denylist:
        if len(term) < 4:
            continue
        if (term in rel_text) if case_sensitive else (term.casefold() in rel_text.casefold()):
            return "skip_private_path"
    if find_residual_markers(rel_text):
        return "skip_sensitive_path"
    return None


def iter_source_files(skill_dir: Path):
    for path in sorted(skill_dir.rglob("*")):
        if path.is_file():
            yield path


def stage_skill(
    skill: str,
    source_root: Path,
    dest_root: Path,
    stage_root: Path,
    denylist: list[tuple[str, str, bool]],
) -> dict:
    src = source_root / skill
    result = {
        "skill": skill,
        "source_found": src.is_dir(),
        "files": [],
        "skipped": [],
        "blocked": [],
        "preserved": [],
        "status": "unchanged",
    }
    dest = dest_root / skill
    if not src.is_dir():
        result["status"] = "missing_source"
        if dest.is_dir():
            for path in sorted(dest.rglob("*")):
                if path.is_file():
                    result["preserved"].append(path.relative_to(dest))
        return result

    staged_rel_paths: set[Path] = set()
    for path in iter_source_files(src):
        rel = path.relative_to(src)
        skip_reason = should_skip_rel(rel, denylist)
        if skip_reason:
            result["skipped"].append((redact_path(rel, denylist), skip_reason))
            continue
        raw = path.read_bytes()
        if b"\x00" in raw:
            result["skipped"].append((redact_path(rel, denylist), "skip_binary"))
            continue
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError:
            result["skipped"].append((redact_path(rel, denylist), "skip_non_utf8"))
            continue

        secrets = find_hard_secrets(text)
        if secrets:
            result["blocked"].append((redact_path(rel, denylist), "hard_secret:" + ",".join(sorted(set(secrets)))))
            continue

        sanitized = sanitize_text(text, denylist)
        if rel.name == "SKILL.md":
            sanitized = inject_runtime_contract(sanitized)
        residual = find_residual_markers(sanitized)
        if residual:
            result["blocked"].append(
                (redact_path(rel, denylist), "residual_sensitive:" + ",".join(residual))
            )
            continue

        staged_path = stage_root / skill / rel
        staged_path.parent.mkdir(parents=True, exist_ok=True)
        staged_path.write_text(sanitized, encoding="utf-8")
        mode = path.stat().st_mode & 0o777
        os.chmod(staged_path, mode)
        staged_rel_paths.add(rel)

        dest_path = dest_root / skill / rel
        if not dest_path.exists():
            state = "new"
        elif dest_path.read_bytes() == sanitized.encode("utf-8"):
            state = "unchanged"
        else:
            state = "changed"
        result["files"].append((rel, state, staged_path, dest_path, mode))

    if dest.is_dir():
        for path in sorted(dest.rglob("*")):
            if not path.is_file():
                continue
            rel = path.relative_to(dest)
            if any(part in SKIP_DIR_NAMES for part in rel.parts):
                continue
            if rel not in staged_rel_paths:
                result["preserved"].append(rel)

    if result["blocked"]:
        result["status"] = "blocked"
    elif any(state in {"new", "changed"} for _, state, _, _, _ in result["files"]):
        result["status"] = "diff"
    else:
        result["status"] = "unchanged"
    return result


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--source",
        default=str(Path(os.environ.get("CODEX_HOME", Path.home() / ".codex")).expanduser() / "skills"),
        help="Source Codex skills directory (default: ${CODEX_HOME:-~/.codex}/skills)",
    )
    parser.add_argument("--dest", default=str(DEFAULT_DEST), help="Destination skills directory in this repository")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--check", action="store_true", help="Check whether the repository matches sanitized source (default)")
    mode.add_argument("--dry-run", action="store_true", help="Show the sanitized sync plan without writing")
    mode.add_argument("--apply", action="store_true", help="Write sanitized skills into the destination")
    parser.add_argument(
        "--only",
        action="append",
        default=[],
        help=(
            "Sync only the named skill; may be repeated or comma-separated. "
            "Required for mobile-ui-automation, android-real-device-testing, and "
            "ios-real-device-testing because they are excluded from the default workflow sync."
        ),
    )
    parser.add_argument("--denylist", help="Path to a private denylist file (otherwise SKILL_SYNC_DENYLIST or ~/.codex/private/skill-sync-denylist.txt)")
    parser.add_argument(
        "--stage",
        help="Write sanitized review copies to a directory outside this repository; does not modify the destination",
    )
    parser.add_argument(
        "--force",
        action="store_true",
        help="With --apply, allow overwriting existing repository files after manual review",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    if args.stage and (args.apply or args.dry_run or args.check):
        print("--stage cannot be combined with --check, --dry-run, or --apply", file=sys.stderr)
        return 2
    if args.force and not args.apply:
        print("--force is only valid with --apply", file=sys.stderr)
        return 2
    source_root = Path(args.source).expanduser().resolve()
    dest_root = Path(args.dest).expanduser().resolve()
    denylist = load_denylist(args.denylist)

    selected: list[str] = []
    if args.only:
        for value in args.only:
            for item in value.split(","):
                name = item.strip()
                if name:
                    selected.append(name)
    else:
        selected = list(DEFAULT_SYNC_SKILLS)
    unknown = sorted(set(selected) - set(CORE_SKILLS))
    if unknown:
        print("Unknown skill(s): " + ", ".join(unknown), file=sys.stderr)
        return 2

    print(f"Source: {source_root}")
    print(f"Destination: {dest_root}")
    print(f"Denylist entries: {len(denylist)}")
    print("Mode: " + ("apply" if args.apply else "stage" if args.stage else "dry-run" if args.dry_run else "check"))
    if not any(args.check or args.dry_run or args.apply for _ in [0]):
        args.check = True

    with tempfile.TemporaryDirectory(prefix="codex-skill-export-") as temp_dir:
        stage_root = Path(temp_dir)
        results = [
            stage_skill(skill, source_root, dest_root, stage_root, denylist)
            for skill in selected
        ]

        hard_blocked = False
        changes = 0
        for result in results:
            print(f"\n[{result['skill']}] {result['status']}")
            if not result["source_found"]:
                print("  source skill not found; repository copy preserved" if result["preserved"] else "  source and destination missing")
            for rel, state, _, _, _ in result["files"]:
                if state != "unchanged":
                    print(f"  {state}: {redact_path(rel, denylist)}")
                    changes += 1
            for rel, reason in result["skipped"]:
                print(f"  {reason}: {rel}")
            for rel, reason in result["blocked"]:
                print(f"  BLOCKED {reason}: {rel}")
                hard_blocked = True
            for rel in result["preserved"]:
                print(f"  preserved (not in source): {redact_path(rel, denylist)}")

        print("\nSummary: "
              f"changed_or_new={changes}, "
              f"blocked={sum(len(r['blocked']) for r in results)}, "
              f"skipped={sum(len(r['skipped']) for r in results)}")

        if args.stage:
            stage_out = Path(args.stage).expanduser().resolve()
            if stage_out == REPO_ROOT or REPO_ROOT in stage_out.parents:
                print("Refusing to stage inside the repository; use a directory under /tmp or another external path.", file=sys.stderr)
                return 2
            staged_count = 0
            for result in results:
                for rel, _state, staged_path, _dest_path, mode in result["files"]:
                    target = stage_out / result["skill"] / rel
                    target.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(staged_path, target)
                    os.chmod(target, mode)
                    staged_count += 1
            print(f"Staged {staged_count} sanitized file(s): {stage_out}")
            print("Review the staged files against the repository before using --apply --force.")
            return 1 if hard_blocked else 0

        if args.apply:
            if hard_blocked:
                print("Refusing to write: hard secrets or blocked files were found.", file=sys.stderr)
                return 1
            changed_existing = [
                (result["skill"], rel)
                for result in results
                for rel, state, _staged, _dest, _mode in result["files"]
                if state == "changed"
            ]
            if changed_existing and not args.force:
                print(
                    "Refusing to overwrite existing repository files without --force. "
                    "Review with --stage <external-dir> or --dry-run first:",
                    file=sys.stderr,
                )
                for skill, rel in changed_existing:
                    print(f"  {skill}/{rel}", file=sys.stderr)
                return 1
            written = 0
            for result in results:
                for _, state, staged_path, dest_path, mode in result["files"]:
                    if state == "unchanged":
                        continue
                    dest_path.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(staged_path, dest_path)
                    os.chmod(dest_path, mode)
                    written += 1
            print(f"Applied {written} file(s).")
            return 0

        if args.dry_run:
            return 1 if hard_blocked else 0
        return 1 if hard_blocked or changes else 0


if __name__ == "__main__":
    raise SystemExit(main())
