#!/usr/bin/env bash
set -euo pipefail

STRICT=0
while [[ $# -gt 0 ]]; do
  case "$1" in
    --strict) STRICT=1; shift ;;
    -h|--help)
      cat <<'EOF'
Check Android/iOS real-device automation readiness.

Usage:
  doctor.sh [--strict]

Without --strict this script always exits 0 after printing the report.
With --strict it exits 1 when any [FAIL] or [ACTION] item remains.
EOF
      exit 0
      ;;
    *) echo "Unknown option: $1" >&2; exit 2 ;;
  esac
done

if [[ -t 1 ]]; then
  C_BLUE=$'\033[1;34m'
  C_GREEN=$'\033[1;32m'
  C_YELLOW=$'\033[1;33m'
  C_RED=$'\033[1;31m'
  C_RESET=$'\033[0m'
else
  C_BLUE=""; C_GREEN=""; C_YELLOW=""; C_RED=""; C_RESET=""
fi

FAILURES=0
ACTIONS=0

info() { printf '%s[INFO]%s %s\n' "$C_BLUE" "$C_RESET" "$*"; }
ok() { printf '%s[OK]%s %s\n' "$C_GREEN" "$C_RESET" "$*"; }
fail() { printf '%s[FAIL]%s %s\n' "$C_RED" "$C_RESET" "$*"; FAILURES=$((FAILURES + 1)); }
action() { printf '%s[ACTION]%s %s\n' "$C_YELLOW" "$C_RESET" "$*"; ACTIONS=$((ACTIONS + 1)); }

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/Library/Android/sdk/platform-tools:$PATH"

if [[ "$(uname -s)" == "Darwin" ]]; then
  ok "OS: macOS $(sw_vers -productVersion 2>/dev/null || true)"
else
  info "OS: $(uname -s) (iOS automation requires macOS)"
fi

info "== Core tools =="
for tool in git python3 node npm adb appium; do
  if command -v "$tool" >/dev/null 2>&1; then
    ok "$tool: $(command -v "$tool")"
  else
    fail "Missing command: $tool"
  fi
done

if command -v adb >/dev/null 2>&1; then
  info "adb devices:"
  adb devices 2>&1 | sed 's/^/       /'
  if adb devices 2>/dev/null | awk 'NR > 1 && $2 == "device" {found=1} END {exit found ? 0 : 1}'; then
    ok "Android device connected and authorized"
  else
    action "No authorized Android device. Enable USB debugging, connect USB, accept the RSA prompt."
  fi
fi

if [[ "$(uname -s)" == "Darwin" ]]; then
  info "== iOS toolchain =="
  if xcodebuild -version >/dev/null 2>&1; then
    ok "Xcode: $(xcodebuild -version 2>/dev/null | tr '\n' ' ')"
  else
    fail "Xcode not available (App Store install + launch once + accept license)"
  fi
  if xcrun devicectl list devices >/dev/null 2>&1; then
    ok "devicectl available"
    local_devices=$(xcrun devicectl list devices 2>&1 || true)
    printf '%s\n' "$local_devices" | sed 's/^/       /'
    udid=$(printf '%s\n' "$local_devices" | awk '/ connected / {for (i = 1; i <= NF; i++) if (length($i) == 36 && $i ~ /^[0-9A-Fa-f-]+$/) {print $i; exit}}')
    if [[ -n "$udid" ]]; then
      ok "iOS device connected: $udid"
      lock_state=$(xcrun devicectl device info lockState --device "$udid" 2>&1 || true)
      if printf '%s' "$lock_state" | grep -Eq 'passcodeRequired:?[[:space:]]*false|"passcodeRequired"[[:space:]]*:[[:space:]]*false'; then
        ok "iOS device unlocked"
      else
        action "iPhone may be locked; unlock it and set Auto-Lock to Never (UDID: $udid)"
      fi
    else
      action "No connected iPhone. Connect USB, unlock, Trust this Mac, enable Developer Mode."
    fi
  else
    fail "xcrun devicectl unavailable"
  fi

  if [[ -x /usr/bin/automationmodetool ]]; then
    automation_state=$(/usr/bin/automationmodetool 2>&1 || true)
    if printf '%s' "$automation_state" | grep -q 'DOES NOT REQUIRE user authentication'; then
      ok "Automation Mode: no user authentication required"
    elif printf '%s' "$automation_state" | grep -q 'requires user authentication'; then
      action "Run: sudo /usr/bin/automationmodetool enable-automationmode-without-authentication"
    else
      info "automationmodetool output: $(printf '%s' "$automation_state" | tr '\n' ' ')"
    fi
  else
    info "automationmodetool not available (may not be required on this macOS/Xcode version)"
  fi

  identities=$(security find-identity -v -p codesigning 2>/dev/null | grep 'Apple Development' || true)
  if [[ -n "$identities" ]]; then
    ok "Apple Development signing identity present"
    printf '%s\n' "$identities" | sed 's/^/       /'
  else
    action "No Apple Development identity. Open Xcode -> Settings -> Accounts and create/download a development certificate."
  fi
fi

info "== Appium =="
if command -v appium >/dev/null 2>&1; then
  ok "Appium version: $(appium -v 2>/dev/null | head -n 1)"
  drivers=$(appium driver list --installed --json 2>/dev/null || true)
  if [[ -n "$drivers" ]]; then
    driver_summary=$(printf '%s' "$drivers" | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
    print(", ".join("{}@{}".format(k, v.get("version", "?")) for k, v in sorted(data.items())) or "none")
except Exception as exc:
    print("unparseable: {}".format(exc))
' 2>/dev/null || echo "unparseable")
    ok "Installed Appium drivers: $driver_summary"
    for driver in uiautomator2 xcuitest; do
      if printf '%s' "$drivers" | python3 -c 'import json,sys; d=json.load(sys.stdin); sys.exit(0 if sys.argv[1] in d else 1)' "$driver" 2>/dev/null; then
        ok "Appium driver present: $driver"
      else
        action "Install Appium driver: appium driver install $driver"
      fi
    done
  fi
else
  fail "Appium not installed (npm install -g appium)"
fi

if curl -fsS --max-time 2 http://127.0.0.1:4723/status >/dev/null 2>&1; then
  ok "Appium server is running at http://127.0.0.1:4723"
else
  action "Appium server not running. Start with: appium --port 4723 --log-level info"
fi

tunnels=$(curl -fsS --max-time 2 http://127.0.0.1:42314/remotexpc/tunnels 2>/dev/null || true)
if [[ -n "$tunnels" ]]; then
  total=$(printf '%s' "$tunnels" | python3 -c 'import json,sys; print(json.load(sys.stdin).get("metadata", {}).get("totalTunnels", 0))' 2>/dev/null || echo 0)
  if [[ "$total" =~ ^[0-9]+$ ]] && (( total > 0 )); then
    ok "RemoteXPC tunnel registry: $total tunnel(s)"
  else
    info "RemoteXPC tunnel registry has 0 tunnels (optional; Appium can fall back to appium-ios-device)"
  fi
else
  info "RemoteXPC tunnel registry not running (optional: sudo appium driver run xcuitest tunnel-creation)"
fi

info "== Codex skills =="
SKILL_ROOT="${CODEX_HOME:-$HOME/.codex}/skills"
for skill in mobile-ui-automation android-real-device-testing ios-real-device-testing; do
  if [[ -f "$SKILL_ROOT/$skill/SKILL.md" ]]; then
    ok "Skill installed: $SKILL_ROOT/$skill"
  else
    action "Skill not installed: $skill (run ./scripts/install-skills.sh from the repository)"
  fi
done

info "== Summary =="
printf 'Failures: %d\n' "$FAILURES"
printf 'Manual actions: %d\n' "$ACTIONS"
if (( FAILURES == 0 && ACTIONS == 0 )); then
  echo "STATUS: READY"
else
  echo "STATUS: NEEDS_ATTENTION"
fi

if (( STRICT == 1 && (FAILURES > 0 || ACTIONS > 0) )); then
  exit 1
fi
