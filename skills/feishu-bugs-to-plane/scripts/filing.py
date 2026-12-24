#!/usr/bin/env python3
"""Preview normalized Feishu issues or file the reviewed groups in Plane."""
import argparse
from collections import defaultdict
import fcntl
from html import escape
import json
from pathlib import Path
import re
import sys
import time
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import Request, urlopen
from uuid import NAMESPACE_URL, uuid5

shared = Path(__file__).resolve().parents[2] / "plane-bug-check" / "scripts"
sys.path.insert(0, str(shared))
from check_product_name import check_display_name
from notification_guard import check_history, initial_state_id, preflight_create
from plane_config import get_settings, load_token, product_display, require
from retest_comment import Comment, HEADERS

PLATFORMS = ("Android", "iOS", "H5", "服务端")
DIMENSIONS = ("功能交互", "埋点", "多语言")
DIMENSION_ALIASES = {"功能与交互": "功能交互"}
PRIORITIES = {"P0": "urgent", "P1": "high", "P2": "medium", "P3": "low"}
NINE_FIELDS = ("title", "steps", "actual", "expected", "impact", "source")
SEVEN_FIELDS = ("acceptance", "precondition", "steps", "actual", "expected", "evidence")
SEVEN_HEADERS = ["验收项", "平台", "前置条件", "步骤", "问题现象", "预期", "证据"]


def read_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def text_field(obj, key):
    value = obj.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"清单缺少 {key}")
    return value.strip()


def link(url, label):
    if urlsplit(url).scheme not in ("https", "http") or not urlsplit(url).netloc:
        raise ValueError(f"无效的证据链接：{url}")
    return f'<a href="{escape(url, quote=True)}">{escape(label)}</a>'


def prepare(doc):
    url = text_field(doc, "url")
    prefix = text_field(doc, "prefix")
    token = text_field(doc, "document_id")
    if not re.fullmatch(r"【[^【】]+】", prefix):
        raise ValueError("prefix 需使用【需求简称】格式")
    table_format = doc.get("table_format", "nine_column")
    if table_format not in {"nine_column", "seven_column"}:
        raise ValueError("table_format 只能是 nine_column 或 seven_column")
    fields = SEVEN_FIELDS if table_format == "seven_column" else NINE_FIELDS
    headers = SEVEN_HEADERS if table_format == "seven_column" else HEADERS
    product = product_display(get_settings())
    link(url, "飞书原文")
    groups = defaultdict(list)
    keys = set()
    for row in doc["rows"]:
        for field in ("id", "platform", "dimension", "priority", *fields):
            text_field(row, field)
        platform = row["platform"]
        dimension = DIMENSION_ALIASES.get(row["dimension"], row["dimension"])
        if platform not in PLATFORMS or dimension not in DIMENSIONS or row["priority"] not in PRIORITIES:
            raise ValueError(f"检查 {row['id']} 的平台、维度、优先级")
        if table_format == "seven_column" and dimension == "功能交互":
            text_field(row, "title")
        identity = (platform, dimension, row["id"])
        if identity in keys:
            raise ValueError(f"重复行 {identity}")
        keys.add(identity)
        groups[(platform, dimension, row["id"] if dimension == "功能交互" else "")].append(row)
    plans = []
    number = 0
    for platform in PLATFORMS:
        for dimension in DIMENSIONS:
            buckets = [rs for (p, d, _), rs in groups.items() if (p, d) == (platform, dimension)]
            for rs in sorted(buckets, key=lambda bucket: min(r["priority"] for r in bucket)):
                ordered = sorted(rs, key=lambda r: r["priority"])
                title = ordered[0]["title"] if dimension == "功能交互" else f"{dimension}问题汇总（{len(rs)} 项）"
                titles = {r["ticket_title"] for r in ordered if r.get("ticket_title")}
                if len(titles) > 1:
                    raise ValueError(f"{platform} {dimension} 汇总单标题不一致")
                name = f"{prefix}{platform}｜{titles.pop() if titles else title}"
                heading = platform + " · " + dimension
                if product:
                    heading = product + " · " + heading
                html = "<p>" + escape(heading) + "</p>"
                html += "<table><thead><tr>" + "".join(f"<th><p>{h}</p></th>" for h in headers) + "</tr></thead><tbody>"
                for r in ordered:
                    if table_format == "seven_column":
                        cells = [r["acceptance"], platform, r["precondition"], r["steps"],
                                 r["actual"], r["expected"], r["evidence"]]
                    else:
                        number += 1
                        cells = [str(number), platform, r["priority"]] + [r[k] for k in NINE_FIELDS]
                    cells = [escape(v) for v in cells]
                    for evidence in r.get("links", []):
                        cells[-1] += " " + link(evidence["url"], evidence["label"])
                    html += "<tr>" + "".join(f"<td><p>{v}</p></td>" for v in cells) + "</tr>"
                html += "</tbody></table><p>" + link(url, "飞书问题文档")
                if doc.get("revision"):
                    html += " · 修订 " + escape(str(doc["revision"]))
                html += "</p>"
                if doc.get("baseline"):
                    html += "<p>" + escape(doc["baseline"]) + "</p>"
                ids = [r["id"] for r in ordered]
                identity_parts = [token, platform, dimension, sorted(ids)]
                if table_format == "seven_column":
                    identity_parts.append("seven_column")
                identity = json.dumps(identity_parts, ensure_ascii=False)
                payload = dict(name=name, description_html=html, priority=PRIORITIES[ordered[0]["priority"]],
                               external_source="feishu-bugs-to-plane", external_id=str(uuid5(NAMESPACE_URL, identity)))
                for field in ("name", "description_html"):
                    check_display_name(field, payload[field])
                plans.append((platform, ids, payload))
    names = [draft["name"] for _, _, draft in plans]
    if len(set(names)) != len(names):
        raise ValueError("同批工单标题重复，请合并同根因或用 ticket_title 区分")
    return plans


class Plane:
    def __init__(self):
        self.settings = get_settings()
        require(
            self.settings,
            "PLANE_BASE",
            "PLANE_WORKSPACE",
            "PLANE_PROJECT_ID",
            "PLANE_ISSUE_PREFIX",
        )
        self.base = self.settings["PLANE_BASE"].rstrip("/")
        self.web = (self.settings.get("PLANE_WEB_BASE") or self.base.removesuffix("/api/v1")).rstrip("/")
        self.workspace = self.settings["PLANE_WORKSPACE"]
        project = self.settings["PLANE_PROJECT_ID"]
        self.prefix = self.settings["PLANE_ISSUE_PREFIX"]
        self.ws = "/workspaces/" + self.workspace
        self.project = self.ws + "/projects/" + project
        self.token = load_token(self.settings)

    def call(self, path, data=None, *, internal=False, method=None):
        origin = self.web + "/api" if internal else self.base
        body = None if data is None else json.dumps(data).encode()
        req = Request(origin + path, data=body, method=method,
                      headers={"X-Api-Key": self.token, "Content-Type": "application/json", "Accept": "application/json"})
        for attempt in range(3):
            try:
                with urlopen(req, timeout=30) as response:
                    raw = response.read()
                    return json.loads(raw) if raw else {}
            except HTTPError as error:
                if error.code != 429 or attempt == 2:
                    raise
                wait = error.headers.get("Retry-After", "")
                delay = float(wait) if wait.isdigit() else 15
                if delay > 55:
                    raise
                print(f"Plane 限流，{delay:g} 秒后重试", file=sys.stderr, flush=True)
                time.sleep(max(1, delay))


    def list(self, path, internal=False):
        out, params, seen = [], {}, set()
        while True:
            page = self.call(path + ("?" + urlencode(params) if params else ""), internal=internal)
            if isinstance(page, list):
                return out + page
            out.extend(page["results"])
            if not page.get("next_page_results"):
                return out
            cursor = page["next_cursor"]
            if not cursor or cursor in seen:
                raise ValueError("Plane 分页游标未推进")
            seen.add(cursor)
            params["cursor"] = cursor


def unique_id(objects, value, fields):
    needle = value.strip().lstrip("@").casefold()
    matches = {obj["id"] for obj in objects if any(str(obj.get(k) or "").casefold() == needle for k in fields)}
    if len(matches) != 1:
        raise ValueError(f"无法唯一匹配「{value}」，请核对项目成员邮箱或字段")
    return matches.pop()


def verify(issue, payload, property_name):
    for key in ("name", "assignees", "state", "type", "priority"):
        if issue.get(key) != payload[key]:
            raise ValueError(f"工单 {issue.get('sequence_id')} 回读字段不符：{key}")
    if any((issue.get("properties") or {}).get(k) != v for k, v in payload["properties"].items()):
        raise ValueError(f"工单 {issue.get('sequence_id')} 的 {property_name} 字段不符")
    expected, actual = Comment(payload["description_html"]), Comment(issue["description_html"])
    def contents(comment):
        return [(t.header, t.rows) for t in comment.tables], comment.links, comment.outside_text
    if contents(expected) != contents(actual):
        raise ValueError(f"工单 {issue.get('sequence_id')} 正文或证据链接不符")


def submit(plans, owners, api):
    if not plans:
        return
    needed = {p for p, _, _ in plans}
    missing = sorted(p for p in needed if not isinstance(owners.get(p), str) or not owners[p].strip())
    if missing:
        raise ValueError("请先提供研发负责人：" + "、".join(missing))
    project = api.project
    settings = api.settings
    require(
        settings,
        "PLANE_ME_EMAIL",
        "PLANE_ACTIVE_STATE",
        "PLANE_INITIAL_STATE",
        "PLANE_TESTER_PROPERTY",
        "PLANE_BUG_TYPE",
    )
    workspace_members = api.list(api.ws + "/members/")
    project_ids = {x["id"] for x in api.list(project + "/members/")}
    members = [m for m in workspace_members if m["id"] in project_ids]
    fields = ("email", "display_name", "id")
    resolved = {p: unique_id(members, owners[p], fields) for p in needed}
    tester = unique_id(members, settings["PLANE_ME_EMAIL"], fields)
    property_name = settings["PLANE_TESTER_PROPERTY"]
    bug_name = settings["PLANE_BUG_TYPE"]
    prop = unique_id(api.list(project + "/issue-properties/", internal=True), property_name, ("name",))
    bug = unique_id(api.list(project + "/issue-types/", internal=True), bug_name, ("name",))
    states = api.list(project + "/states/")
    active = unique_id(states, settings["PLANE_ACTIVE_STATE"], ("name",))
    initial = initial_state_id(states, active, settings["PLANE_INITIAL_STATE"])
    path = project + "/issues/"
    existing = api.list(path)
    for _, _, draft in plans:
        collisions = [i for i in existing if i["name"] == draft["name"] and
                      (i.get("external_source"), i.get("external_id")) !=
                      (draft["external_source"], draft["external_id"])]
        if collisions:
            raise ValueError("发现同名工单，请核对来源与覆盖行：" +
                             ", ".join(str(i["sequence_id"]) for i in collisions))
    for platform, ids, draft in plans:
        payload = dict(draft, type=bug, properties={prop: tester})
        final_payload = dict(payload, assignees=[resolved[platform]], state=active)
        own = [i for i in existing if (i.get("external_source"), i.get("external_id")) ==
               (draft["external_source"], draft["external_id"])]
        if len(own) > 1:
            raise ValueError("发现多个相同来源工单：" + draft["name"])
        created = False
        if own:
            item = own[0]
        else:
            try:
                # Match the web UI workflow: create without an assignee in an
                # allowed workflow state, then patch the assignee and active state.
                # This records assignment/state activities for Plane's in-app
                # notifications. Feishu webhook delivery is a separate chain.
                create_payload = dict(payload, state_id=initial)
                preflight_create(create_payload, active)
                item = api.call(path, create_payload, internal=True)
                created = True
            except HTTPError as err:
                if err.code != 409:
                    raise
                item = json.load(err)
                if not item.get("id"):
                    raise ValueError("创建冲突，请按来源回查后继续") from err
        detail_path = path + item["id"] + "/"
        actual = api.call(detail_path)
        if (actual.get("external_source"), actual.get("external_id")) != (draft["external_source"], draft["external_id"]):
            raise ValueError("回读来源不匹配，请核对工单 " + item["id"])
        # Also finalizes a create whose process stopped before activation. This is
        # idempotent because an already-active issue receives no state PATCH.
        patch = {}
        if actual.get("assignees") != [resolved[platform]]:
            patch["assignee_ids"] = [resolved[platform]]
        if actual.get("state") != active:
            patch["state_id"] = active
        if (actual.get("properties") or {}).get(prop) is None:
            patch["properties"] = dict(actual.get("properties") or {}, **{prop: tester})
        if actual.get("type") is None:
            patch["type"] = bug
        if patch:
            api.call(detail_path, patch, method="PATCH", internal=True)
            actual = api.call(detail_path)
        verify(actual, final_payload, property_name)
        # Always fail closed: a reused issue with a handwritten assignee but no
        # activity history cannot notify the developer. Never report success
        # just because the field values look right.
        try:
            check_history(
                api.call(detail_path + "history/", internal=True),
                [resolved[platform]],
                active,
            )
        except ValueError as error:
            raise ValueError(
                f"{api.prefix}-{actual['sequence_id']} 缺少 Plane 通知活动：{error}。"
                "该工单不会触发开发通知；如确认需要补发，运行 "
                f"python3 {shared / 'notification_guard.py'} repair "
                f"{actual['sequence_id']} --owner {owners[platform]}"
            ) from error
        url = f"{api.web}/{api.workspace}/browse/{api.prefix}-{actual['sequence_id']}"
        activity_fields = "+".join(
            field for field in ("assignee_ids", "state_id", "properties", "type") if field in patch
        ) or "reuse"
        print(json.dumps(dict(platform=platform, rows=ids, name=actual["name"], url=url,
                              owner=owners[platform], result="created" if created else "reused",
                              activity_fields=activity_fields,
                              issue_verified=True,
                              activity_verified=True,
                              feishu_delivery="unverified"), ensure_ascii=False), flush=True)
        if not own:
            existing.append(actual)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cli = parser.add_subparsers(dest="action", required=True)
    for mode in ("preview", "submit"):
        sub = cli.add_parser(mode)
        sub.add_argument("manifest")
        if mode == "submit":
            sub.add_argument("--owners", required=True, help="已获用户指定的各平台负责人 JSON 文件")
    args = parser.parse_args()
    manifest = read_json(args.manifest)
    plans = prepare(manifest)
    if args.action == "preview":
        print(json.dumps([dict(platform=p, rows=ids, **draft) for p, ids, draft in plans],
                         ensure_ascii=False, indent=2))
    elif plans:
        api = Plane()
        lock_dir = Path.home() / ".cache" / "plane" / "filing-locks"
        lock_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
        key = uuid5(NAMESPACE_URL, api.base + api.project + "/" + manifest["document_id"])
        with (lock_dir / str(key)).open("a") as lock_file:
            fcntl.flock(lock_file, fcntl.LOCK_EX)
            submit(plans, read_json(args.owners), api)


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError, KeyError) as error:
        sys.exit(str(error))
