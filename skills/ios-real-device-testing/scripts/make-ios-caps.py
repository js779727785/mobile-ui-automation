#!/usr/bin/env python3
"""Generate an Appium XCUITest caps JSON file for a real iPhone.

The generated file intentionally uses safe real-device defaults:
  - useNewWDA: false (keep the WDA install and certificate trust)
  - newCommandTimeout: 3600 (avoid the 60s idle session timeout)
  - allowProvisioningDeviceRegistration: true

Example:
  python3 make-ios-caps.py \
    --udid 00008110-000A000000000000 \
    --bundle-id com.example.app \
    --team-id ABCDE12345 \
    --out /tmp/ios_caps.json
"""

import argparse
import json
from pathlib import Path


def default_wda_bundle_id(bundle_id):
    if "." not in bundle_id:
        raise SystemExit("bundle id must contain at least one dot, e.g. com.example.app")
    prefix = bundle_id.rsplit(".", 1)[0]
    return prefix + ".WebDriverAgentRunner"


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--udid", required=True, help="device UDID from: xcrun devicectl list devices")
    parser.add_argument("--bundle-id", required=True, help="target app bundle id, e.g. com.example.app")
    parser.add_argument("--team-id", required=True, help="Apple Team ID owned by the Xcode account")
    parser.add_argument(
        "--wda-bundle-id",
        help="updatedWDABundleId (default: <bundle prefix>.WebDriverAgentRunner)",
    )
    parser.add_argument(
        "--signing-id",
        default="Apple Development",
        help="xcodeSigningId (default: Apple Development)",
    )
    parser.add_argument(
        "--app-path",
        help="optional local .app/.ipa path to install; omit when the app is already installed",
    )
    parser.add_argument(
        "--no-reset",
        action="store_true",
        help="set appium:noReset=true to preserve app data (e.g. login state)",
    )
    parser.add_argument(
        "--out",
        default="/tmp/ios_caps.json",
        help="output JSON path (default: /tmp/ios_caps.json)",
    )
    args = parser.parse_args()

    wda_bundle_id = args.wda_bundle_id or default_wda_bundle_id(args.bundle_id)
    always = {
        "platformName": "iOS",
        "appium:automationName": "XCUITest",
        "appium:udid": args.udid,
        "appium:bundleId": args.bundle_id,
        "appium:xcodeOrgId": args.team_id,
        "appium:xcodeSigningId": args.signing_id,
        "appium:updatedWDABundleId": wda_bundle_id,
        "appium:usePrebuiltWDA": False,
        "appium:useNewWDA": False,
        "appium:allowProvisioningDeviceRegistration": True,
        "appium:wdaLaunchTimeout": 300000,
        "appium:wdaConnectionTimeout": 300000,
        "appium:newCommandTimeout": 3600,
        "appium:showXcodeLog": True,
    }
    if args.app_path:
        always["appium:app"] = args.app_path
    if args.no_reset:
        always["appium:noReset"] = True

    payload = {"capabilities": {"alwaysMatch": always}}
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n")
    print("saved:", out_path)
    print("wda bundle id:", wda_bundle_id)
    print("start Appium first: appium --port 4723 --log-level info")
    print("create session: python3 ios_ui.py session --caps", out_path)


if __name__ == "__main__":
    main()
