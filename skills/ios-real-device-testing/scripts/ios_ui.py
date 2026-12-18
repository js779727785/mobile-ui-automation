#!/usr/bin/env python3
"""iOS Appium UI helper for real-device testing (XCUITest).

Environment:
  APPIUM_URL    Appium server URL (default http://127.0.0.1:4723)
  IOS_SID_FILE  session id file (default /tmp/ios_sid)

Examples:
  python3 ios_ui.py session --caps /tmp/ios_caps.json
  python3 ios_ui.py texts
  python3 ios_ui.py find "登录" --contains
  python3 ios_ui.py tap-text "登录"
  python3 ios_ui.py shot /tmp/ios-run/02_login.png
  python3 ios_ui.py source /tmp/ios-run/02_login.xml
  python3 ios_ui.py alert text
  python3 ios_ui.py alert dismiss
  python3 ios_ui.py type "user@example.com"
  python3 ios_ui.py swipe 195 650 195 250 --ms 400
  python3 ios_ui.py wait "You're all set" --timeout 30
  python3 ios_ui.py delete-session
"""

import argparse
import base64
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

BASE = os.environ.get("APPIUM_URL", "http://127.0.0.1:4723").rstrip("/")
SID_FILE = Path(os.environ.get("IOS_SID_FILE", "/tmp/ios_sid"))


def session_id():
    sid = SID_FILE.read_text().strip() if SID_FILE.exists() else ""
    if not sid:
        raise SystemExit("no session id; run: ios_ui.py session --caps /tmp/ios_caps.json")
    return sid


def req(method, path, body=None, timeout=120):
    url = BASE + path
    data = json.dumps(body).encode("utf-8") if body is not None else None
    request = urllib.request.Request(
        url, data=data, method=method, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(request, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        raw = err.read().decode("utf-8", errors="replace")
        try:
            return json.loads(raw)
        except ValueError:
            return {"value": {"error": str(err), "message": raw}}


def value_of(response, what="command"):
    if isinstance(response, dict) and "value" in response:
        val = response["value"]
        if isinstance(val, dict) and val.get("error"):
            raise SystemExit(f"{what} failed: {json.dumps(val)[:600]}")
        return val
    return response


def get_source():
    return value_of(req("GET", f"/session/{session_id()}/source", timeout=90), "source")


def parse_nodes(xml_text):
    root = ET.fromstring(xml_text)
    nodes = []
    for el in root.iter():
        try:
            x = float(el.get("x", 0))
            y = float(el.get("y", 0))
            w = float(el.get("width", 0))
            h = float(el.get("height", 0))
        except ValueError:
            continue
        if w <= 0 or h <= 0:
            continue
        nodes.append(
            {
                "type": el.get("type") or "",
                "label": (el.get("label") or "").strip(),
                "name": (el.get("name") or "").strip(),
                "value": (el.get("value") or "").strip(),
                "x": x,
                "y": y,
                "w": w,
                "h": h,
                "cx": x + w / 2,
                "cy": y + h / 2,
                "visible": el.get("visible") == "true",
                "enabled": el.get("enabled") == "true",
            }
        )
    return nodes


def describe(node):
    return node["label"] or node["name"] or node["value"]


def short_type(node):
    return node["type"].replace("XCUIElementType", "")


def find_nodes(nodes, query, exact=True, visible_only=False):
    needle = query.strip()
    matches = []
    for node in nodes:
        if visible_only and not node["visible"]:
            continue
        texts = [node["label"], node["name"], node["value"]]
        if exact:
            hit = any(text == needle for text in texts)
        else:
            hit = any(needle.casefold() in text.casefold() for text in texts if text)
        if hit:
            matches.append(node)
    matches.sort(key=lambda n: (0 if n["visible"] else 1, n["w"] * n["h"]))
    return matches


def tap_xy(x, y):
    return req(
        "POST",
        f"/session/{session_id()}/execute/sync",
        {"script": "mobile: tap", "args": [{"x": x, "y": y}]},
    )


def cmd_session(args):
    raw = args.caps
    if os.path.exists(raw):
        caps = json.loads(Path(raw).read_text())
    else:
        caps = json.loads(raw)
    global BASE
    if args.url:
        BASE = args.url.rstrip("/")
    resp = req("POST", "/session", caps, timeout=args.timeout)
    val = value_of(resp, "session")
    sid = val.get("sessionId")
    if not sid:
        raise SystemExit(f"no sessionId in response: {json.dumps(resp)[:600]}")
    SID_FILE.write_text(sid)
    print(f"sessionId: {sid}")
    print(f"saved: {SID_FILE}")


def cmd_delete_session(args):
    sid = session_id()
    resp = req("DELETE", f"/session/{sid}", timeout=60)
    print(json.dumps(resp, ensure_ascii=False)[:300])
    SID_FILE.unlink(missing_ok=True)


def cmd_texts(args):
    nodes = parse_nodes(get_source())
    seen = set()
    for node in nodes:
        text = describe(node)
        if not text or text in seen:
            continue
        if node["w"] * node["h"] > 390 * 844 * 0.9:
            continue
        if not args.all and not node["visible"]:
            continue
        seen.add(text)
        print(f'{short_type(node):<14} ({node["cx"]:.0f},{node["cy"]:.0f}) {node["w"]:.0f}x{node["h"]:.0f} | {text[:100]}')


def cmd_find(args):
    nodes = parse_nodes(get_source())
    matches = find_nodes(nodes, args.query, exact=not args.contains)
    if not matches:
        print("not found")
        raise SystemExit(1)
    for index, node in enumerate(matches):
        text = " / ".join(t for t in (node["label"], node["name"], node["value"]) if t)
        print(
            f'[{index}] {short_type(node):<14} ({node["cx"]:.0f},{node["cy"]:.0f}) '
            f'{node["w"]:.0f}x{node["h"]:.0f} vis={node["visible"]} en={node["enabled"]} | {text[:140]}'
        )


def cmd_tap_text(args):
    nodes = parse_nodes(get_source())
    matches = find_nodes(nodes, args.text, exact=True)
    if not matches and not args.exact:
        matches = find_nodes(nodes, args.text, exact=False)
    if not matches:
        raise SystemExit(f"text not found: {args.text}")
    if args.nth >= len(matches):
        raise SystemExit(f"only {len(matches)} match(es) for: {args.text}")
    node = matches[args.nth]
    value_of(tap_xy(node["cx"], node["cy"]), "tap")
    print(f'tapped ({node["cx"]:.0f},{node["cy"]:.0f}) {describe(node)[:100]}')


def cmd_tap_xy(args):
    value_of(tap_xy(args.x, args.y), "tap")
    print(f"tapped ({args.x},{args.y})")


def active_element_id():
    resp = req("GET", f"/session/{session_id()}/element/active", timeout=30)
    val = value_of(resp, "active element")
    eid = val.get("ELEMENT") or val.get("element-6066-11e4-a52e-4f735466cecf")
    if not eid:
        raise SystemExit(f"no active element: {json.dumps(resp)[:400]}")
    return eid


def cmd_type(args):
    eid = active_element_id()
    resp = req(
        "POST",
        f"/session/{session_id()}/element/{eid}/value",
        {"text": args.text, "value": list(args.text)},
        timeout=60,
    )
    value_of(resp, "type")
    print(f"typed into active element: {len(args.text)} chars")


def cmd_set_text(args):
    sid = session_id()
    resp = req(
        "POST",
        f"/session/{sid}/element",
        {"using": "accessibility id", "value": args.query},
        timeout=30,
    )
    val = value_of(resp, "element lookup")
    eid = val.get("ELEMENT") or val.get("element-6066-11e4-a52e-4f735466cecf")
    if not eid:
        raise SystemExit(f"element not found: {args.query}")
    resp = req(
        "POST",
        f"/session/{sid}/element/{eid}/value",
        {"text": args.text, "value": list(args.text)},
        timeout=60,
    )
    value_of(resp, "set text")
    print(f"set text on {args.query}")


def cmd_clear(args):
    eid = active_element_id()
    resp = req("POST", f"/session/{session_id()}/element/{eid}/clear", {}, timeout=60)
    value_of(resp, "clear")
    print("cleared active element")


def cmd_swipe(args):
    actions = {
        "actions": [
            {
                "type": "pointer",
                "id": "finger1",
                "parameters": {"pointerType": "touch"},
                "actions": [
                    {"type": "pointerMove", "duration": 0, "x": args.x1, "y": args.y1},
                    {"type": "pointerDown", "button": 0},
                    {"type": "pause", "duration": 120},
                    {"type": "pointerMove", "duration": args.ms, "x": args.x2, "y": args.y2},
                    {"type": "pointerUp", "button": 0},
                ],
            }
        ]
    }
    value_of(req("POST", f"/session/{session_id()}/actions", actions), "swipe")
    print(f"swiped ({args.x1},{args.y1}) -> ({args.x2},{args.y2})")


def cmd_shot(args):
    val = value_of(req("GET", f"/session/{session_id()}/screenshot", timeout=90), "screenshot")
    Path(args.path).write_bytes(base64.b64decode(val))
    print("saved", args.path)


def cmd_source(args):
    text = get_source()
    Path(args.path).write_text(text)
    print("saved", args.path, len(text))


def cmd_alert(args):
    sid = session_id()
    if args.action == "text":
        resp = req("GET", f"/session/{sid}/alert/text", timeout=30)
    else:
        resp = req("POST", f"/session/{sid}/alert/{args.action}", {}, timeout=30)
    print(json.dumps(resp, ensure_ascii=False)[:500])


def cmd_press(args):
    resp = req(
        "POST",
        f"/session/{session_id()}/execute/sync",
        {"script": "mobile: pressButton", "args": [{"name": args.name}]},
    )
    print(json.dumps(resp, ensure_ascii=False)[:300])


def cmd_wait(args):
    deadline = time.time() + args.timeout
    while time.time() < deadline:
        nodes = parse_nodes(get_source())
        matches = find_nodes(nodes, args.text, exact=not args.contains)
        if matches:
            node = matches[0]
            print(f'found ({node["cx"]:.0f},{node["cy"]:.0f}) {describe(node)[:100]}')
            return
        time.sleep(args.interval)
    raise SystemExit(f"timeout waiting for: {args.text}")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    sess = sub.add_parser("session", help="create Appium session and save session id")
    sess.add_argument("--caps", required=True, help="caps JSON file path or inline JSON")
    sess.add_argument("--url", help="Appium URL (default $APPIUM_URL or http://127.0.0.1:4723)")
    sess.add_argument("--timeout", type=int, default=300, help="session request timeout seconds")
    sess.set_defaults(func=cmd_session)

    delete = sub.add_parser("delete-session", help="quit current Appium session")
    delete.set_defaults(func=cmd_delete_session)

    texts = sub.add_parser("texts", help="print visible elements with coordinates")
    texts.add_argument("--all", action="store_true", help="include invisible elements")
    texts.set_defaults(func=cmd_texts)

    find = sub.add_parser("find", help="find elements by label/name/value")
    find.add_argument("query")
    find.add_argument("--contains", action="store_true")
    find.set_defaults(func=cmd_find)

    tap_text = sub.add_parser("tap-text", help="tap element by text (exact first, then contains)")
    tap_text.add_argument("text")
    tap_text.add_argument("--exact", action="store_true", help="only exact matches")
    tap_text.add_argument("--nth", type=int, default=0)
    tap_text.set_defaults(func=cmd_tap_text)

    tap = sub.add_parser("tap-xy", help="tap coordinates (pt)")
    tap.add_argument("x", type=float)
    tap.add_argument("y", type=float)
    tap.set_defaults(func=cmd_tap_xy)

    type_cmd = sub.add_parser("type", help="type into the focused element")
    type_cmd.add_argument("text")
    type_cmd.set_defaults(func=cmd_type)

    set_text = sub.add_parser("set-text", help="set text on element found by accessibility id")
    set_text.add_argument("query")
    set_text.add_argument("text")
    set_text.set_defaults(func=cmd_set_text)

    clear = sub.add_parser("clear", help="clear the focused element")
    clear.set_defaults(func=cmd_clear)

    swipe = sub.add_parser("swipe", help="swipe gesture in pt")
    swipe.add_argument("x1", type=float)
    swipe.add_argument("y1", type=float)
    swipe.add_argument("x2", type=float)
    swipe.add_argument("y2", type=float)
    swipe.add_argument("--ms", type=int, default=400)
    swipe.set_defaults(func=cmd_swipe)

    shot = sub.add_parser("shot", help="save screenshot")
    shot.add_argument("path")
    shot.set_defaults(func=cmd_shot)

    source = sub.add_parser("source", help="save page source XML")
    source.add_argument("path")
    source.set_defaults(func=cmd_source)

    alert = sub.add_parser("alert", help="system alert: text | accept | dismiss")
    alert.add_argument("action", choices=["text", "accept", "dismiss"])
    alert.set_defaults(func=cmd_alert)

    press = sub.add_parser("press", help="press hardware button: home | volumeup | volumedown | action")
    press.add_argument("name")
    press.set_defaults(func=cmd_press)

    wait = sub.add_parser("wait", help="wait until text appears in page source")
    wait.add_argument("text")
    wait.add_argument("--contains", action="store_true")
    wait.add_argument("--timeout", type=float, default=30)
    wait.add_argument("--interval", type=float, default=1.0)
    wait.set_defaults(func=cmd_wait)

    return parser


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
