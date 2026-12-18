#!/usr/bin/env python3
"""ADB UI helper for Android real-device testing.

Examples:
  python3 adb_ui.py devices
  python3 adb_ui.py info --pkg com.example.app
  python3 adb_ui.py dump --out /tmp/run/screen.xml
  python3 adb_ui.py texts
  python3 adb_ui.py find "Next"
  python3 adb_ui.py tap-text "Next"
  python3 adb_ui.py shot /tmp/run/screen.png
  python3 adb_ui.py toast-tap 540 2000 /tmp/run/toast
  python3 adb_ui.py swipe 540 1800 540 600 --duration 300
"""

import argparse
import re
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path


def run_adb(serial, args, binary=False):
    cmd = ["adb"] + (["-s", serial] if serial else []) + args
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        sys.stderr.write(result.stderr.decode("utf-8", errors="replace"))
        raise SystemExit(result.returncode)
    if binary:
        return result.stdout
    return result.stdout.decode("utf-8", errors="replace")


def resolve_serial(explicit):
    if explicit:
        return explicit
    out = run_adb(None, ["devices"])
    devices = []
    for line in out.splitlines()[1:]:
        parts = line.split()
        if len(parts) >= 2 and parts[1] == "device":
            devices.append(parts[0])
    if len(devices) == 1:
        return devices[0]
    if not devices:
        raise SystemExit("no android device connected")
    raise SystemExit("multiple devices, pass --serial: " + ", ".join(devices))


def parse_bounds(value):
    match = re.match(r"\[(\d+),(\d+)\]\[(\d+),(\d+)\]", value or "")
    if not match:
        return None
    x1, y1, x2, y2 = map(int, match.groups())
    return x1, y1, x2, y2


def center(bounds):
    x1, y1, x2, y2 = bounds
    return (x1 + x2) // 2, (y1 + y2) // 2


def dump_xml(serial):
    last_error = ""
    for _ in range(3):
        out = run_adb(serial, ["shell", "uiautomator", "dump", "/sdcard/window_dump.xml"])
        if "dumped" in out.lower():
            return run_adb(serial, ["exec-out", "cat", "/sdcard/window_dump.xml"], binary=True)
        last_error = out.strip()
        time.sleep(0.6)
    raise SystemExit("uiautomator dump failed: " + last_error)


def parse_nodes(xml_bytes):
    root = ET.fromstring(xml_bytes)
    nodes = []
    for element in root.iter("node"):
        text = (element.get("text") or "").strip()
        desc = (element.get("content-desc") or "").strip()
        bounds = parse_bounds(element.get("bounds"))
        if not bounds:
            continue
        x1, y1, x2, y2 = bounds
        nodes.append({
            "text": text,
            "desc": desc,
            "bounds": bounds,
            "center": center(bounds),
            "clickable": element.get("clickable") == "true",
            "area": max(1, (x2 - x1) * (y2 - y1)),
        })
    return nodes


def label(node):
    if node["text"] and node["desc"]:
        return f'{node["text"]} / {node["desc"]}'
    return node["text"] or node["desc"] or "-"


def cmd_devices(args):
    print(run_adb(None, ["devices"]).rstrip())


def cmd_info(args):
    serial = resolve_serial(args.serial)
    props = {}
    for key in ("ro.product.model", "ro.build.version.release", "ro.build.version.sdk"):
        props[key] = run_adb(serial, ["shell", "getprop", key]).strip()
    size = run_adb(serial, ["shell", "wm", "size"]).strip()
    print(f"serial: {serial}")
    print(f"model: {props['ro.product.model']}")
    print(f"android: {props['ro.build.version.release']} (sdk {props['ro.build.version.sdk']})")
    print(f"screen: {size}")
    if args.pkg:
        out = run_adb(serial, ["shell", "dumpsys", "package", args.pkg])
        for line in out.splitlines():
            if "versionName=" in line or "versionCode=" in line:
                print(line.strip())


def cmd_dump(args):
    serial = resolve_serial(args.serial)
    xml_bytes = dump_xml(serial)
    if args.out:
        Path(args.out).write_bytes(xml_bytes)
        print(f"saved: {args.out}")
    for node in parse_nodes(xml_bytes):
        if node["text"] or node["desc"]:
            x, y = node["center"]
            flag = " click" if node["clickable"] else ""
            print(f"{label(node)} | ({x},{y}) | {node['bounds']}{flag}")


def cmd_texts(args):
    serial = resolve_serial(args.serial)
    for node in parse_nodes(dump_xml(serial)):
        if node["text"] or node["desc"]:
            print(label(node))


def find_matches(serial, query, exact=False):
    nodes = parse_nodes(dump_xml(serial))
    needle = query.strip().casefold()
    matches = []
    for node in nodes:
        values = [node["text"].casefold(), node["desc"].casefold()]
        if exact:
            hit = needle in values
        else:
            hit = any(needle in value for value in values if value)
        if hit:
            matches.append(node)
    matches.sort(key=lambda node: node["area"])
    return matches


def cmd_find(args):
    serial = resolve_serial(args.serial)
    matches = find_matches(serial, args.query, args.exact)
    if not matches:
        print("not found")
        raise SystemExit(1)
    for index, node in enumerate(matches):
        x, y = node["center"]
        print(f"[{index}] {label(node)} | ({x},{y}) | {node['bounds']}")


def cmd_tap_text(args):
    serial = resolve_serial(args.serial)
    matches = find_matches(serial, args.query, args.exact)
    if not matches:
        raise SystemExit(f"not found: {args.query}")
    if args.nth >= len(matches):
        raise SystemExit(f"only {len(matches)} match(es) for: {args.query}")
    node = matches[args.nth]
    x, y = node["center"]
    run_adb(serial, ["shell", "input", "tap", str(x), str(y)])
    print(f"tapped: {label(node)} | ({x},{y})")


def cmd_tap(args):
    serial = resolve_serial(args.serial)
    run_adb(serial, ["shell", "input", "tap", str(args.x), str(args.y)])
    print(f"tapped: ({args.x},{args.y})")


def cmd_shot(args):
    serial = resolve_serial(args.serial)
    data = run_adb(serial, ["exec-out", "screencap", "-p"], binary=True)
    Path(args.path).write_bytes(data)
    print(f"saved: {args.path}")


def cmd_type(args):
    serial = resolve_serial(args.serial)
    text = args.text.replace(" ", "%s")
    run_adb(serial, ["shell", "input", "text", text])
    print(f"typed: {args.text}")


def cmd_key(args):
    serial = resolve_serial(args.serial)
    keys = {"back": "4", "home": "3", "enter": "66", "delete": "67", "power": "26"}
    code = keys.get(args.key.lower(), args.key)
    run_adb(serial, ["shell", "input", "keyevent", code])
    print(f"key: {args.key}")


def cmd_swipe(args):
    serial = resolve_serial(args.serial)
    run_adb(serial, ["shell", "input", "swipe", str(args.x1), str(args.y1), str(args.x2), str(args.y2),
                     str(args.duration)])
    print(f"swiped: ({args.x1},{args.y1}) -> ({args.x2},{args.y2})")


def cmd_toast_tap(args):
    serial = resolve_serial(args.serial)
    run_adb(serial, ["shell", "input", "tap", str(args.x), str(args.y)])
    for index in range(args.count):
        time.sleep(args.interval)
        path = f"{args.prefix}_{index:02d}.png"
        Path(path).write_bytes(run_adb(serial, ["exec-out", "screencap", "-p"], binary=True))
        print(f"saved: {path}")


def build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    def add_serial(subparser):
        subparser.add_argument("--serial", help="adb serial (auto when one device)")

    devices = sub.add_parser("devices", help="list connected devices")
    devices.set_defaults(func=cmd_devices)

    info = sub.add_parser("info", help="device and app version info")
    add_serial(info)
    info.add_argument("--pkg", help="app package name")
    info.set_defaults(func=cmd_info)

    dump = sub.add_parser("dump", help="dump UI XML and print text/desc with tap centers")
    add_serial(dump)
    dump.add_argument("--out", help="save raw XML to this path")
    dump.set_defaults(func=cmd_dump)

    texts = sub.add_parser("texts", help="print visible text/desc lines")
    add_serial(texts)
    texts.set_defaults(func=cmd_texts)

    find = sub.add_parser("find", help="find nodes by text/desc")
    add_serial(find)
    find.add_argument("query")
    find.add_argument("--exact", action="store_true")
    find.set_defaults(func=cmd_find)

    tap_text = sub.add_parser("tap-text", help="tap a node by text/desc")
    add_serial(tap_text)
    tap_text.add_argument("query")
    tap_text.add_argument("--exact", action="store_true")
    tap_text.add_argument("--nth", type=int, default=0)
    tap_text.set_defaults(func=cmd_tap_text)

    tap = sub.add_parser("tap", help="tap coordinates")
    add_serial(tap)
    tap.add_argument("x", type=int)
    tap.add_argument("y", type=int)
    tap.set_defaults(func=cmd_tap)

    shot = sub.add_parser("shot", help="save a screenshot")
    add_serial(shot)
    shot.add_argument("path")
    shot.set_defaults(func=cmd_shot)

    type_cmd = sub.add_parser("type", help="input text (ASCII)")
    add_serial(type_cmd)
    type_cmd.add_argument("text")
    type_cmd.set_defaults(func=cmd_type)

    key = sub.add_parser("key", help="send keyevent (back/home/enter/delete/power or code)")
    add_serial(key)
    key.add_argument("key")
    key.set_defaults(func=cmd_key)

    swipe = sub.add_parser("swipe", help="swipe gesture")
    add_serial(swipe)
    swipe.add_argument("x1", type=int)
    swipe.add_argument("y1", type=int)
    swipe.add_argument("x2", type=int)
    swipe.add_argument("y2", type=int)
    swipe.add_argument("--duration", type=int, default=300)
    swipe.set_defaults(func=cmd_swipe)

    toast_tap = sub.add_parser("toast-tap", help="tap then capture rapid screenshots for toasts")
    add_serial(toast_tap)
    toast_tap.add_argument("x", type=int)
    toast_tap.add_argument("y", type=int)
    toast_tap.add_argument("prefix")
    toast_tap.add_argument("--count", type=int, default=6)
    toast_tap.add_argument("--interval", type=float, default=0.4)
    toast_tap.set_defaults(func=cmd_toast_tap)

    return parser


def main():
    args = build_parser().parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
