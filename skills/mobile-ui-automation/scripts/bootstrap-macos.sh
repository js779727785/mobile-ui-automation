#!/usr/bin/env bash
set -euo pipefail

DRY_RUN=0
CHECK_ONLY=0
DO_ANDROID=1
DO_IOS=1

usage() {
  cat <<'EOF'
Install or verify macOS prerequisites for Android/iOS real-device UI automation.

Usage:
  bootstrap-macos.sh [options]

Options:
  --check         Only check what is missing; do not install anything.
  --dry-run       Print install commands without executing them.
  --android-only  Skip iOS checks/installations.
  --ios-only      Skip Android checks/installations.
  -h, --help      Show this help.

What it installs (when missing):
  - Homebrew formula: node, android-platform-tools
  - Global npm package: appium
  - Appium drivers: uiautomator2, xcuitest

Manual steps that cannot be safely automated (Xcode login/team, device trust,
Automation Mode sudo, sandbox purchase confirmation) are printed as [ACTION].
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --check) CHECK_ONLY=1; DRY_RUN=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    --android-only) DO_IOS=0; shift ;;
    --ios-only) DO_ANDROID=0; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

if (( DO_ANDROID == 0 && DO_IOS == 0 )); then
  echo "Cannot combine --android-only and --ios-only." >&2
  exit 2
fi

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

run() {
  if (( DRY_RUN == 1 )); then
    printf '+ '
    printf '%q ' "$@"
    printf '\n'
  else
    "$@"
  fi
}

if [[ "$(uname -s)" != "Darwin" ]]; then
  echo "This bootstrap script targets macOS (Darwin). On Linux, install adb, node, npm and Appium manually." >&2
  exit 1
fi

export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/Library/Android/sdk/platform-tools:$PATH"

if command -v brew >/dev/null 2>&1; then
  ok "Homebrew: $(brew --version | head -n 1)"
else
  fail "Homebrew not found. Install it from https://brew.sh and rerun this script."
fi

install_formula() {
  local formula="$1"
  if brew list --formula "$formula" >/dev/null 2>&1; then
    ok "Homebrew formula present: $formula"
    return 0
  fi
  if (( CHECK_ONLY == 1 )); then
    fail "Missing Homebrew formula: $formula (run: brew install $formula)"
    return 0
  fi
  if ! command -v brew >/dev/null 2>&1; then
    return 0
  fi
  info "Installing Homebrew formula: $formula"
  if (( DRY_RUN == 1 )); then
    run brew install "$formula"
    return 0
  fi
  if run brew install "$formula"; then
    ok "Installed Homebrew formula: $formula"
  else
    fail "Failed to install Homebrew formula: $formula"
  fi
}

ensure_node() {
  if ! command -v node >/dev/null 2>&1 || ! command -v npm >/dev/null 2>&1; then
    install_formula node
    if (( DRY_RUN == 1 )); then
      info "Dry-run: node/npm would be installed"
      return 0
    fi
    hash -r 2>/dev/null || true
  fi
  if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
    ok "Node.js: $(node --version) / npm: $(npm --version)"
  else
    fail "node/npm not found after installation attempt."
  fi
}

ensure_appium() {
  if command -v appium >/dev/null 2>&1; then
    ok "Appium: $(appium -v 2>/dev/null | head -n 1)"
    return 0
  fi
  if (( CHECK_ONLY == 1 )); then
    fail "Appium not installed (run: npm install -g appium)"
    return 0
  fi
  if ! command -v npm >/dev/null 2>&1; then
    fail "npm not available; cannot install Appium."
    return 0
  fi
  info "Installing Appium globally with npm"
  if (( DRY_RUN == 1 )); then
    run npm install -g appium
    return 0
  fi
  if run npm install -g appium; then
    hash -r 2>/dev/null || true
    if command -v appium >/dev/null 2>&1; then
      ok "Appium installed: $(appium -v 2>/dev/null | head -n 1)"
    else
      fail "Appium install command finished but 'appium' is not in PATH."
    fi
  else
    fail "npm install -g appium failed (check npm global prefix permissions)."
  fi
}

driver_installed() {
  local driver="$1"
  appium driver list --installed --json 2>/dev/null | python3 -c '
import json, sys
try:
    data = json.load(sys.stdin)
    sys.exit(0 if sys.argv[1] in data else 1)
except Exception:
    sys.exit(1)
' "$driver" 2>/dev/null
}

ensure_driver() {
  local driver="$1"
  if ! command -v appium >/dev/null 2>&1; then
    return 0
  fi
  if driver_installed "$driver"; then
    ok "Appium driver present: $driver"
    return 0
  fi
  if (( CHECK_ONLY == 1 )); then
    fail "Missing Appium driver: $driver (run: appium driver install $driver)"
    return 0
  fi
  info "Installing Appium driver: $driver"
  if run appium driver install "$driver"; then
    ok "Installed Appium driver: $driver"
  else
    fail "Failed to install Appium driver: $driver"
  fi
}

setup_android() {
  info "== Android prerequisites =="
  if ! command -v adb >/dev/null 2>&1; then
    install_formula android-platform-tools
    export PATH="/opt/homebrew/bin:/usr/local/bin:$HOME/Library/Android/sdk/platform-tools:$PATH"
    hash -r 2>/dev/null || true
  fi
  if command -v adb >/dev/null 2>&1; then
    ok "adb: $(command -v adb) ($(adb version 2>/dev/null | head -n 1))"
    ensure_driver uiautomator2
    local devices
    devices=$(adb devices 2>/dev/null | awk 'NR > 1 && ($2 == "device" || $2 == "unauthorized" || $2 == "offline") {print $1" "$2}')
    if [[ -z "$devices" ]]; then
      action "No Android device detected. Enable USB debugging, connect by USB, accept the RSA prompt, then run: adb devices"
    elif printf '%s\n' "$devices" | grep -q ' unauthorized'; then
      action "Android device is unauthorized. Unlock the phone and accept 'Allow USB debugging', then run: adb devices"
    elif printf '%s\n' "$devices" | grep -q ' offline'; then
      action "Android device is offline. Reconnect the USB cable or revoke/authorize USB debugging."
    else
      ok "Android device(s): $(printf '%s' "$devices" | tr '\n' '; ')"
    fi
  else
    fail "adb not found. Install Android platform-tools (brew install android-platform-tools or Android Studio)."
  fi
}

setup_ios() {
  info "== iOS prerequisites =="
  if xcode-select -p >/dev/null 2>&1; then
    ok "xcode-select: $(xcode-select -p)"
  else
    action "Xcode command line tools not configured. Install Xcode from the App Store and launch it once."
  fi
  if xcodebuild -version >/dev/null 2>&1; then
    ok "Xcode: $(xcodebuild -version 2>/dev/null | tr '\n' ' ')"
  else
    fail "Xcode not available. Install Xcode from the App Store, launch it once, and accept the license."
  fi
  if xcrun devicectl list devices >/dev/null 2>&1; then
    ok "devicectl available"
  else
    fail "xcrun devicectl unavailable; update Xcode / command line tools."
  fi
  ensure_driver xcuitest

  local identities
  identities=$(security find-identity -v -p codesigning 2>/dev/null | grep 'Apple Development' || true)
  if [[ -n "$identities" ]]; then
    ok "Apple Development signing identity found:"
    printf '%s\n' "$identities" | sed 's/^/       /'
  else
    action "No Apple Development signing identity found. Open Xcode -> Settings (Cmd+,) -> Accounts, add an Apple ID, and create/download a development certificate."
  fi

  if [[ -x /usr/bin/automationmodetool ]]; then
    local automation_state
    automation_state=$(/usr/bin/automationmodetool 2>&1 || true)
    if printf '%s' "$automation_state" | grep -q 'DOES NOT REQUIRE user authentication'; then
      ok "Automation Mode: does not require user authentication"
    elif printf '%s' "$automation_state" | grep -q 'requires user authentication'; then
      action "Enable Automation Mode (requires macOS admin password):"
      echo "       sudo /usr/bin/automationmodetool enable-automationmode-without-authentication"
      echo "       # Or show a GUI admin prompt:"
      echo "       osascript -e 'do shell script \"/usr/bin/automationmodetool enable-automationmode-without-authentication\" with administrator privileges'"
    else
      info "automationmodetool output: $(printf '%s' "$automation_state" | tr '\n' ' ')"
    fi
  else
    info "automationmodetool not present (older macOS/Xcode may not require it)."
  fi

  local devices udid lock_state
  devices=$(xcrun devicectl list devices 2>&1 || true)
  udid=$(printf '%s\n' "$devices" | awk '/ connected / {for (i = 1; i <= NF; i++) if (length($i) == 36 && $i ~ /^[0-9A-Fa-f-]+$/) {print $i; exit}}')
  if [[ -n "$udid" ]]; then
    ok "Connected iOS device: $udid"
    lock_state=$(xcrun devicectl device info lockState --device "$udid" 2>&1 || true)
    if printf '%s' "$lock_state" | grep -Eq 'passcodeRequired:?[[:space:]]*false|"passcodeRequired"[[:space:]]*:[[:space:]]*false'; then
      ok "iOS device is unlocked (passcode not required for automation)"
    else
      action "iPhone may be locked. Unlock it, set Auto-Lock to Never, then verify with: xcrun devicectl device info lockState --device $udid"
    fi
  else
    action "No connected iPhone found. Connect by USB, unlock, tap 'Trust', enable Developer Mode, then rerun doctor."
  fi

  info "Xcode/iOS manual steps: sign in Apple ID in Xcode -> select a Team ID owned by that account -> install WDA once -> trust the developer certificate in iPhone Settings > General > VPN & Device Management -> set Auto-Lock to Never."
}

ensure_node
ensure_appium

if (( DO_ANDROID == 1 )); then
  setup_android
fi

if (( DO_IOS == 1 )); then
  setup_ios
fi

info "== Summary =="
printf 'Install/check failures: %d\n' "$FAILURES"
printf 'Manual actions still needed: %d\n' "$ACTIONS"
if (( FAILURES > 0 )); then
  echo "Fix [FAIL] items and rerun: $0"
  exit 1
fi
if (( ACTIONS > 0 )); then
  echo "Complete [ACTION] items manually, then run doctor.sh to confirm."
fi
