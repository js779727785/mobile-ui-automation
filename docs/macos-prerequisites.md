# macOS 双端前置依赖

本文给出从一台新 Mac 到可跑 Android / iOS 真机 UI 自动化的完整前置条件。可自动化的部分由 `skills/mobile-ui-automation/scripts/bootstrap-macos.sh` 完成；涉及账号、信任、管理员认证与物理确认的步骤必须由用户完成。

## 1. 一次性自动安装

```bash
./install.sh                 # bootstrap + 安装 skills + doctor
# 或只检查/安装依赖：
bash skills/mobile-ui-automation/scripts/bootstrap-macos.sh
bash skills/mobile-ui-automation/scripts/bootstrap-macos.sh --check
bash skills/mobile-ui-automation/scripts/bootstrap-macos.sh --dry-run
```

`bootstrap-macos.sh` 会检查并安装：

- Homebrew formula：`node`、`android-platform-tools`
- 全局 npm 包：`appium`
- Appium drivers：`uiautomator2`、`xcuitest`

Homebrew 或 Xcode 等无法安全自动安装的组件会以 `[FAIL]` / `[ACTION]` 提示。

## 2. Android 前置

1. 安装 ADB（`bootstrap-macos.sh` 会自动 `brew install android-platform-tools`；也可使用 Android Studio 自带 platform-tools）。

```bash
adb version
adb devices -l
```

2. 手机开启「开发者选项 → USB 调试」，部分厂商还需允许 USB 安装/安全设置调试。
3. 连接 USB，解锁手机并在 RSA 授权弹窗点「允许」。
4. `adb devices` 应显示 `<SERIAL> device`；出现 `unauthorized` 需重新授权，出现 `offline` 需重插线/重启 adb。
5. 记录设备信息：

```bash
adb -s <SERIAL> shell getprop ro.product.model
adb -s <SERIAL> shell getprop ro.build.version.release
adb -s <SERIAL> shell wm size
```

6. （可选）需要 Appium UiAutomator2 时确认驱动已安装并启动 Appium：

```bash
appium driver list --installed
appium --port 4723 --log-level info
```

Android 的 ADB 辅助脚本不依赖 Appium，可先直接使用。

## 3. iOS 前置

### 3.1 Xcode 与系统工具

1. 从 App Store 安装 Xcode，首次启动并同意 license、安装附加组件。
2. 确认命令行工具与 Xcode：

```bash
xcode-select -p
xcodebuild -version
xcrun devicectl list devices
```

若 `xcodebuild` 提示需要同意 license，执行 `sudo xcodebuild -license accept`（需管理员权限）。若 `xcrun devicectl` 不存在，升级 Xcode。

### 3.2 Apple ID 与 Team ID

1. Xcode → Settings（⌘,）→ Accounts → `+` → 登录 Apple ID。
2. 选择账号后查看团队列表；`xcodeOrgId` 必须填该账号实际拥有的 Team ID（个人免费 Team 也可用于 WDA，但描述文件通常 7 天有效）。
3. 可辅助查看本机签名身份：

```bash
security find-identity -v -p codesigning
```

输出中的括号内通常为 Team ID，如 `Apple Development: Name (TEAMID)`。不要把本机输出原样提交到仓库或报告。

### 3.3 iPhone 连接与开发者模式

1. USB 连接 iPhone，解锁并点「信任此电脑」。
2. 设置 → 隐私与安全性 → 开发者模式（若未出现，先用 Xcode 连接设备后再看），开启并按提示重启。
3. 验证：

```bash
xcrun devicectl list devices
xcrun devicectl device info details --device <UDID>
xcrun devicectl device info lockState --device <UDID>
```

应看到设备 `connected`、`developerModeStatus: enabled`、`pairingState: paired`；测试时保持解锁、自动锁定设为「永不」，`lockState` 为 `passcodeRequired: false`、`unlockedSinceBoot: true`。

### 3.4 Mac Automation Mode

如果系统存在 `/usr/bin/automationmodetool`，检查：

```bash
/usr/bin/automationmodetool
```

- 输出包含 `DOES NOT REQUIRE user authentication to enable Automation Mode` → 正常（`Automation Mode is disabled` 表示尚未启用，下次 UI 测试会自动启用）。
- 输出包含 `requires user authentication to enable Automation Mode` → 需要管理员执行：

```bash
sudo /usr/bin/automationmodetool enable-automationmode-without-authentication
```

若 CLI 执行 sudo 报 `sudo: a password is required`，请用户在自己的终端执行，或弹出管理员认证框：

```bash
osascript -e 'do shell script "/usr/bin/automationmodetool enable-automationmode-without-authentication" with administrator privileges'
```

未处理时 xcodebuild 可能在约 60–65 秒后报 `Timed out while enabling automation mode`（exit 65）。

### 3.5 Appium、WDA 与证书信任

1. 确认 Appium 与 XCUITest 驱动：

```bash
appium -v
appium driver list --installed
appium --port 4723 --log-level info
```

2. 生成 caps（首次会构建并安装 WDA）：

```bash
python3 skills/ios-real-device-testing/scripts/make-ios-caps.py \
  --udid <UDID> \
  --bundle-id <BUNDLE_ID> \
  --team-id <TEAM_ID> \
  --wda-bundle-id <WDA_BUNDLE_ID> \
  --out /tmp/ios_caps.json
```

默认 caps 已设置 `useNewWDA: false`（避免重装 WDA 重置信任）、`newCommandTimeout: 3600`、`wdaLaunchTimeout/wdaConnectionTimeout: 300000`、`allowProvisioningDeviceRegistration: true`。

3. 首次建会话并信任：

```bash
python3 skills/ios-real-device-testing/scripts/ios_ui.py session --caps /tmp/ios_caps.json
```

首次会话可能 10–25 秒或更久，不要中途取消。安装 WDA 后到 iPhone「设置 → 通用 → VPN 与设备管理」信任对应开发者证书；之后保持 `useNewWDA: false` 复用，不要重复重装。

4. 验证 WDA 已安装：

```bash
xcrun devicectl device process launch --device <UDID> <WDA_BUNDLE_ID>.xctrunner
```

出现 `Launched application` 说明可启动。

### 3.6（可选）RemoteXPC 隧道

设备连接解锁后另开终端：

```bash
sudo appium driver run xcuitest tunnel-creation
```

验证：

```bash
curl -s http://127.0.0.1:42314/remotexpc/tunnels
```

`totalTunnels > 0` 为佳。无隧道时 Appium 可回退 `appium-ios-device`，基础 UI 自动化（点击/截图/取 XML）实测仍可用；若日志出现 `No tunnel found` 但功能正常，不必阻塞测试。

### 3.7 StoreKit 沙盒（涉及内购/订阅时）

- iPhone 登录 Apple 沙盒测试账号；
- 触发购买后，系统购买面板需人工在手机上连按两下侧边键确认；
- 成功弹窗 `You're all set` 可点 OK；随后验证 App 内权益与记录；
- 页面/权益可能延迟刷新，先返回重进或等待同步，不直接判 bug。

## 4. 前置检查清单

Android：

```text
[ ] adb 可用，adb devices 显示 device
[ ] 手机解锁、USB 调试已授权
[ ] 已记录设备型号/Android 版本/分辨率/包名版本
[ ] （可选）Appium + uiautomator2 已安装
```

iOS：

```text
[ ] Xcode 已安装并启动过，xcodebuild -version 正常
[ ] Xcode Accounts 已登录 Apple ID，有可用 Team ID
[ ] iPhone 已连接、解锁、信任此电脑、开发者模式开启
[ ] automationmodetool 不需要用户认证（如系统存在该工具）
[ ] Appium 已启动，xcuitest 驱动已安装
[ ] caps 已生成，useNewWDA=false、newCommandTimeout=3600
[ ] WDA 已安装并在 iPhone 信任证书
[ ] 自动锁定设为永不，设备保持解锁
[ ] （可选）tunnel-creation 已启动
[ ] （如涉及）沙盒账号已登录
```

最终运行：

```bash
bash skills/mobile-ui-automation/scripts/doctor.sh
```

按输出中剩余 `[FAIL]` / `[ACTION]` 逐项处理后即可开始测试。
