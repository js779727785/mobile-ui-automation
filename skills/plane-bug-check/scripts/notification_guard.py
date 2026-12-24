#!/usr/bin/env python3
"""Guard Plane bug notification readiness.

Plane only records an assignee activity when the assignment is applied by a
follow-up PATCH using ``assignee_ids``. Creating an issue with the v1
``assignees`` field, or creating it already active, writes the fields but does
not create the activity/subscriber needed by the notification chain.

This module is the shared contract used by ``feishu-bugs-to-plane`` and the
``plane-bug-check`` skill:

* reject create payloads that carry assignees or the active state;
* require ``assignees`` and ``state`` activities before calling a bug
  notification-ready;
* optionally repair an existing issue with a real, visible state/assignee
  change when the caller explicitly asks for it.
"""

import argparse
import json
import sys
import time
from pathlib import Path
from urllib.error import HTTPError
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from plane_config import get_settings, is_placeholder, load_token, require

FORBIDDEN_CREATE_KEYS = ("assignees", "assignee_ids", "state")


def _ids(value):
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return list(value)


def preflight_create(payload, active_state_id):
    """Reject a create payload that would suppress notification activity."""
    bad = [key for key in FORBIDDEN_CREATE_KEYS if key in payload]
    if bad:
        raise ValueError(
            "创建请求不得携带 " + ", ".join(bad)
            + "；请先无负责人、非激活状态创建，再用 assignee_ids/state_id PATCH"
        )
    if payload.get("state_id") == active_state_id:
        raise ValueError(
            "创建请求不得直接写入激活状态；请先建到非激活状态，再 PATCH state_id 到激活状态"
        )
    return True


def _has_activity(history, field, identifier):
    return any(
        item.get("field") == field and item.get("new_identifier") == identifier
        for item in history
    )


def check_history(history, assignee_ids, active_state_id, *, require_assignee=True, require_state=True):
    """Require the activities Plane uses to build notifications."""
    if not isinstance(history, list):
        raise ValueError("工单活动记录不可读，无法确认通知触发条件")
    if require_assignee:
        owners = _ids(assignee_ids)
        if not owners:
            raise ValueError("工单没有负责人，无法确认负责人新增活动")
        for owner in owners:
            if not _has_activity(history, "assignees", owner):
                raise ValueError(
                    "工单缺少负责人新增活动；创建时很可能用了 v1 assignees 字段，"
                    "开发不会进入订阅通知链路"
                )
    if require_state and not _has_activity(history, "state", active_state_id):
        raise ValueError("工单缺少状态变更到激活状态的活动，状态通知不会触发")
    return True


class Plane:
    def __init__(self, settings=None):
        self.settings = settings or get_settings()
        require(self.settings, "PLANE_BASE", "PLANE_WORKSPACE", "PLANE_PROJECT_ID")
        self.base = self.settings["PLANE_BASE"].rstrip("/")
        self.web = self.settings.get("PLANE_WEB_BASE") or self.base.removesuffix("/api/v1")
        self.web = self.web.rstrip("/")
        self.workspace = self.settings["PLANE_WORKSPACE"]
        self.project_id = self.settings["PLANE_PROJECT_ID"]
        self.prefix = self.settings.get("PLANE_ISSUE_PREFIX", "").strip()
        if not self.prefix or is_placeholder(self.prefix):
            raise ValueError(
                "缺少 PLANE_ISSUE_PREFIX 配置：请在本地 Plane 配置中提供真实工单前缀，"
                "不要使用占位值"
            )
        self.ws = "/workspaces/" + self.workspace
        self.project = self.ws + "/projects/" + self.project_id
        self.token = load_token(self.settings)

    def call(self, path, data=None, *, method=None, internal=False):
        origin = self.web + "/api" if internal else self.base
        body = None if data is None else json.dumps(data).encode()
        request = Request(
            origin + path,
            data=body,
            method=method,
            headers={
                "X-Api-Key": self.token,
                "Content-Type": "application/json",
                "Accept": "application/json",
            },
        )
        try:
            with urlopen(request, timeout=30) as response:
                raw = response.read()
                return json.loads(raw) if raw else {}
        except HTTPError as error:
            if error.code == 429:
                wait = error.headers.get("Retry-After", "")
                time.sleep(float(wait) if wait.isdigit() else 15)
                return self.call(path, data, method=method, internal=internal)
            raise

    def _list(self, path):
        out, cursor, seen = [], None, set()
        while True:
            sep = "&" if "?" in path else "?"
            suffix = sep + urlencode({"cursor": cursor}) if cursor else ""
            page = self.call(path + suffix)
            if isinstance(page, list):
                return out + page
            out.extend(page.get("results") or [])
            if not page.get("next_page_results"):
                return out
            cursor = page.get("next_cursor")
            if not cursor or cursor in seen:
                raise ValueError("Plane 分页游标未推进")
            seen.add(cursor)

    def issues(self):
        return self._list(self.project + "/issues/?per_page=100")

    def issue_by_sequence(self, sequence_id):
        for issue in self.issues():
            if int(issue.get("sequence_id") or 0) == int(sequence_id):
                return issue
        raise ValueError(f"{self.prefix}-{sequence_id} 不存在")

    def history(self, issue_id):
        return self.call(self.project + "/issues/" + issue_id + "/history/", internal=True)

    def patch(self, issue_id, data):
        return self.call(
            self.project + "/issues/" + issue_id + "/", data, method="PATCH", internal=True
        )

    def states(self):
        return self._list(self.project + "/states/")

    def members(self):
        return self._list(self.ws + "/members/")


def state_id(states, name):
    for state in states:
        if state.get("name") == name:
            return state["id"]
    raise ValueError(f"项目没有状态「{name}」")


def initial_state_id(states, active_id, preferred_name=None):
    preferred = [state for state in states if state.get("name") == preferred_name] if preferred_name else []
    started = [state for state in states if state.get("group") == "started"]
    fallback = [state for state in states if state.get("group") not in ("completed", "cancelled")]
    for candidates in (preferred, started, fallback):
        for state in candidates:
            if state.get("id") != active_id:
                return state["id"]
    raise ValueError("项目没有可用于创建后更新的非激活状态")


def resolve_members(plane, names):
    members = plane.members()
    found = []
    for name in names:
        needle = name.strip().lstrip("@").casefold()
        matches = {
            member["id"]
            for member in members
            if needle in {
                str(member.get("display_name") or "").casefold(),
                str(member.get("email") or "").casefold(),
            }
        }
        if len(matches) != 1:
            raise ValueError(f"无法唯一匹配负责人「{name}」")
        found.append(matches.pop())
    return found


def repair_issue_notification(plane, issue, owner_ids, active_id, initial_id, timeout=20):
    """Create real assignee/state activities for an existing issue.

    This is intentionally explicit: the caller must have user consent because
    the repair sends new notifications to the owner.
    """
    owner_ids = _ids(owner_ids)
    history = plane.history(issue["id"])
    repaired = []
    if any(not _has_activity(history, "assignees", owner) for owner in owner_ids):
        plane.patch(issue["id"], {"assignee_ids": []})
        time.sleep(0.5)
        plane.patch(issue["id"], {"assignee_ids": owner_ids})
        repaired.append("assignees")
    if not _has_activity(history, "state", active_id):
        plane.patch(issue["id"], {"state_id": initial_id})
        time.sleep(0.5)
        plane.patch(issue["id"], {"state_id": active_id})
        repaired.append("state")
    if not repaired:
        return []
    deadline = time.time() + timeout
    while True:
        history = plane.history(issue["id"])
        try:
            check_history(history, owner_ids, active_id)
            return repaired
        except ValueError:
            if time.time() >= deadline:
                raise
            time.sleep(1)


def configured_state(name, env_key):
    if name:
        return name
    value = get_settings().get(env_key, "").strip()
    if not value or is_placeholder(value):
        raise ValueError(f"缺少 {env_key} 配置：请指定 Plane 状态名")
    return value


def check(sequence_id):
    plane = Plane()
    issue = plane.issue_by_sequence(sequence_id)
    owners = _ids(issue.get("assignees"))
    active_name = configured_state(None, "PLANE_ACTIVE_STATE")
    active_id = state_id(plane.states(), active_name)
    check_history(plane.history(issue["id"]), owners, active_id)
    print(json.dumps({
        "sequence_id": int(sequence_id),
        "issue_id": issue["id"],
        "owners": owners,
        "active_state_id": active_id,
        "notification_ready": True,
    }, ensure_ascii=False))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    check_parser = sub.add_parser("check", help="校验工单是否具备通知活动")
    check_parser.add_argument("sequence_id", type=int)
    repair_parser = sub.add_parser("repair", help="显式补发通知活动（会给负责人发通知）")
    repair_parser.add_argument("sequence_id", type=int)
    repair_parser.add_argument("--owner", required=True, action="append", help="负责人姓名或邮箱，可重复")
    repair_parser.add_argument("--state", help="激活状态名（默认读取 PLANE_ACTIVE_STATE）")
    repair_parser.add_argument("--initial-state", help="初始非激活状态名（默认读取 PLANE_INITIAL_STATE）")
    preflight_parser = sub.add_parser("preflight", help="校验创建 payload")
    preflight_parser.add_argument("payload")
    preflight_parser.add_argument("--active-state-id", required=True)
    sub.add_parser("self-test", help="运行无网络的契约自检")
    args = parser.parse_args()
    if args.action == "check":
        check(args.sequence_id)
    elif args.action == "repair":
        plane = Plane()
        issue = plane.issue_by_sequence(args.sequence_id)
        owners = resolve_members(plane, args.owner)
        states = plane.states()
        active_name = configured_state(args.state, "PLANE_ACTIVE_STATE")
        initial_name = args.initial_state or plane.settings.get("PLANE_INITIAL_STATE") or None
        if initial_name and is_placeholder(initial_name):
            initial_name = None
        active_id = state_id(states, active_name)
        initial_id = state_id(states, initial_name) if initial_name else initial_state_id(states, active_id)
        if _ids(issue.get("assignees")) != owners:
            plane.patch(issue["id"], {"assignee_ids": owners})
        if issue.get("state_id") != active_id:
            plane.patch(issue["id"], {"state_id": active_id})
        repaired = repair_issue_notification(plane, issue, owners, active_id, initial_id)
        print(json.dumps({"sequence_id": args.sequence_id, "repaired": repaired,
                          "notification_ready": True}, ensure_ascii=False))
    elif args.action == "preflight":
        payload = json.loads(Path(args.payload).read_text(encoding="utf-8"))
        preflight_create(payload, args.active_state_id)
        print(json.dumps({"preflight": "ok"}, ensure_ascii=False))
    elif args.action == "self-test":
        for bad in ({"assignees": ["u"]}, {"assignee_ids": ["u"]}, {"state": "s"}, {"state_id": "a"}):
            try:
                preflight_create(bad, "a")
            except ValueError:
                pass
            else:
                raise SystemExit(f"preflight accepted forbidden payload: {bad}")
        preflight_create({"state_id": "b"}, "a")
        good = [
            {"field": "assignees", "new_identifier": "u"},
            {"field": "state", "new_identifier": "a"},
        ]
        check_history(good, ["u"], "a")
        for bad_history in ([good[0]], [good[1]], []):
            try:
                check_history(bad_history, ["u"], "a")
            except ValueError:
                pass
            else:
                raise SystemExit("check_history accepted incomplete activity")
        print("self-test ok")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, OSError) as error:
        print(str(error), file=sys.stderr)
        raise SystemExit(1)
