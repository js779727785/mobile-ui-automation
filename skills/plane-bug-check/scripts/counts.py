#!/usr/bin/env python3
"""Fetch Plane issue comments concurrently and report latest residual counts."""

import concurrent.futures
import html
import json
import re
import subprocess
import sys
from urllib.parse import urlencode

from plane_config import get_settings, load_token, require


def parse_comment(comment):
    comment_html = comment.get("comment_html") or ""
    text = re.sub(r"</tr>", "\n", comment_html)
    text = re.sub(r"</t[dh]>", " | ", text)
    text = re.sub(r"<br\s*/?>", "\n", text)
    text = re.sub(r"<[^>]+>", "", text)
    body = "\n".join(
        line.strip()
        for line in html.unescape(text).split("\n")
        if line.strip()
    )

    rows = 0
    for row in re.findall(r"<tr[^>]*>(.*?)</tr>", comment_html, re.S):
        cells = re.findall(r"<t[dh][^>]*>(.*?)</t[dh]>", row, re.S)
        if cells and re.sub(r"<[^>]+>", "", cells[0]).strip().isdigit():
            rows += 1

    declared = None
    match = re.search(r"最新剩余\s*(\d+)\s*个", body)
    if match:
        declared = int(match.group(1))
    else:
        match = re.search(r"剩余问题[（(]([^）)\n]+)[）)]", body)
        if match:
            counts = [int(value) for value in re.findall(r"(\d+)\s*项", match.group(1))]
            if counts:
                declared = sum(counts)
        if declared is None:
            match = re.search(r"剩余问题\s*(\d+)\s*项", body)
            if match:
                declared = int(match.group(1))

    if declared is None and any(
        phrase in body
        for phrase in (
            "当前剩余项无需修复",
            "这个已解决",
            "已全部修复",
            "全部修复",
            "不用测",
            "不用复测",
            "无剩余",
            "已闭环",
        )
    ):
        declared = 0

    is_conclusion = (
        declared is not None
        or rows > 0
        or "剩余问题" in body
        or "最新剩余" in body
    )
    return body, rows, declared, is_conclusion


def get_json(url, token):
    response = subprocess.run(
        [
            "curl",
            "-sS",
            "-f",
            "-m",
            "30",
            "-H",
            f"X-Api-Key: {token}",
            "-H",
            "Accept: application/json",
            url,
        ],
        capture_output=True,
        text=True,
        check=True,
    )
    return json.loads(response.stdout)


def fetch_comments(issue_id, base, workspace, project, token):
    url = f"{base}/workspaces/{workspace}/projects/{project}/issues/{issue_id}/comments/"
    comments = []
    cursor = None
    while True:
        page_url = url if not cursor else f"{url}?{urlencode({'cursor': cursor})}"
        response = get_json(page_url, token)
        if isinstance(response, list):
            comments.extend(response)
            break
        comments.extend(response.get("results") or [])
        if not response.get("next_page_results"):
            break
        cursor = response.get("next_cursor")
        if not cursor:
            break
    return comments


def one_issue(sequence, issue_id, config):
    prefix = config["prefix"]
    try:
        comments = fetch_comments(issue_id, **config)
    except (OSError, subprocess.CalledProcessError, json.JSONDecodeError):
        return sequence, None, f"ERROR: failed to read {prefix}-{sequence}"

    if not comments:
        return sequence, prefix + "-" + sequence + "\t-\t-\t-\t0\t-\tNO_COMMENTS", None

    comments.sort(key=lambda comment: comment.get("created_at") or "", reverse=True)
    latest_at = comments[0].get("created_at") or "-"

    conclusion = None
    parsed = None
    for comment in comments:
        body, rows, declared, is_conclusion = parse_comment(comment)
        if is_conclusion:
            conclusion = comment
            parsed = (rows, declared)
            break
    if conclusion is None:
        _, rows, declared, _ = parse_comment(comments[0])
        parsed = (rows, declared)

    rows, declared = parsed
    conclusion_at = (conclusion or comments[0]).get("created_at") or "-"
    count = declared if declared is not None else (rows if rows > 0 else None)
    is_valid = declared is None or declared == rows
    line = "\t".join(
        (
            prefix + "-" + sequence,
            latest_at,
            conclusion_at,
            str(declared if declared is not None else "-"),
            str(rows),
            str(count if count is not None else "-"),
            "OK" if is_valid else "MISMATCH",
        )
    )
    return sequence, line, None


def main():
    verify = "--verify" in sys.argv[1:]
    sequences = [value for value in sys.argv[1:] if value != "--verify"]
    if not sequences:
        print("usage: counts.py [--verify] <sequence_id...>", file=sys.stderr)
        return 2

    settings = get_settings()
    require(
        settings,
        "PLANE_BASE",
        "PLANE_WORKSPACE",
        "PLANE_PROJECT_ID",
        "PLANE_ISSUE_PREFIX",
        "PLANE_CACHE_FILE",
    )
    cache_path = settings["PLANE_CACHE_FILE"]
    with open(cache_path, encoding="utf-8") as cache_file:
        cache = json.load(cache_file)

    issues = {
        str(issue["sequence_id"]): issue["id"]
        for issue in cache.get("issues", [])
    }
    missing = [sequence for sequence in sequences if sequence not in issues]
    if missing:
        for sequence in missing:
            print(
                f"ERROR: {settings['PLANE_ISSUE_PREFIX']}-{sequence} not found in project",
                file=sys.stderr,
            )
        return 3

    token = load_token(settings)

    config = {
        "base": settings["PLANE_BASE"].rstrip("/"),
        "workspace": settings["PLANE_WORKSPACE"],
        "project": settings["PLANE_PROJECT_ID"],
        "prefix": settings["PLANE_ISSUE_PREFIX"],
        "token": token,
    }

    with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
        results = list(
            executor.map(
                lambda sequence: one_issue(sequence, issues[sequence], config),
                sequences,
            )
        )

    failed = False
    mismatch = False
    for _, line, error in results:
        if error:
            print(error, file=sys.stderr)
            failed = True
            continue
        print(line)
        if line.endswith("\tMISMATCH"):
            mismatch = True

    if failed:
        return 3
    if verify and mismatch:
        return 5
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
