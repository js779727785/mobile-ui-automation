# Android 真机 UI 自动化

Android 侧以 ADB 为主：不依赖 Appium 就能完成 UI XML dump、文本/描述定位点击、截图、输入、按键、滑动和 toast 连拍；需要更复杂的手势或元素定位时可选 Appium UiAutomator2。

## 1. 前置条件

见 [macos-prerequisites.md](macos-prerequisites.md) 的 Android 部分。最小条件：

- `adb` 在 PATH 中；
- 手机开启 USB 调试并已授权；
- `adb devices` 显示 `<SERIAL> device`。

## 2. 辅助脚本命令

脚本位置：`skills/android-real-device-testing/scripts/adb_ui.py`。多设备时所有命令都加 `--serial <SERIAL>`。

| 命令 | 作用 | 示例 |
|---|---|---|
| `devices` | 列出已连接设备 | `python3 .../adb_ui.py devices` |
| `info` | 型号/Android 版本/分辨率/包版本 | `python3 .../adb_ui.py info --pkg <APP_PACKAGE>` |
| `dump` | dump 当前 UI XML，并打印文本/描述 + 点击中心 | `python3 .../adb_ui.py dump --out /tmp/run/home.xml` |
| `texts` | 只打印当前可见文本/描述 | `python3 .../adb_ui.py texts` |
| `find` | 按文本/描述查找节点 | `python3 .../adb_ui.py find "下一步" --exact` |
| `tap-text` | 按文本/描述点击 | `python3 .../adb_ui.py tap-text "下一步" --nth 0` |
| `tap` | 按坐标点击 | `python3 .../adb_ui.py tap 540 1800` |
| `shot` | 保存截图 | `python3 .../adb_ui.py shot /tmp/run/home.png` |
| `type` | 输入 ASCII 文本 | `python3 .../adb_ui.py type "user@example.com"` |
| `key` | 按键（back/home/enter/delete/power 或数字 keycode） | `python3 .../adb_ui.py key back` |
| `swipe` | 滑动 | `python3 .../adb_ui.py swipe 540 1800 540 600 --duration 300` |
| `toast-tap` | 点击后连续截图抓 toast/短暂提示 | `python3 .../adb_ui.py toast-tap 540 2000 /tmp/run/toast` |

## 3. 标准测试循环

```bash
EVID="/tmp/android-test-$(date +%Y%m%d-%H%M%S)"
mkdir -p "$EVID"

python3 skills/android-real-device-testing/scripts/adb_ui.py devices
python3 skills/android-real-device-testing/scripts/adb_ui.py info --pkg <APP_PACKAGE>
python3 skills/android-real-device-testing/scripts/adb_ui.py shot "$EVID/00_launch.png"
python3 skills/android-real-device-testing/scripts/adb_ui.py dump --out "$EVID/00_launch.xml"
python3 skills/android-real-device-testing/scripts/adb_ui.py tap-text "登录"
python3 skills/android-real-device-testing/scripts/adb_ui.py dump --out "$EVID/01_login.xml"
python3 skills/android-real-device-testing/scripts/adb_ui.py shot "$EVID/01_login.png"
```

要点：

- 每次操作前先 `dump` 或 `texts`，确认当前页面与弹窗，不盲点坐标；
- 关键状态保存「截图 + UI XML」双证据，文件名含序号/页面/动作/状态；
- 页面变化或等待异步结果时，先 `wait` 式轮询：重复 `texts`/`find`，不要只 sleep 一次就断言失败；
- 返回/关闭/冷启动/切后台/重复进入等异常路径单独记录结果。

## 4. 常见测试场景

### 登录与账号切换

- 登录方式按用户当次指定（邮箱验证码/密码/第三方）；
- 输入验证码或密码后不要回显或写入证据文件；
- 账号状态（新用户/老用户/已订阅/未订阅等）用匿名角色记录，不写邮箱；
- 切换账号前确认已登出或清除会话，避免残留状态影响后续用例。

### 支付/订阅/广告（如涉及）

- 仅使用 Google Play 测试卡/测试订阅/测试广告配置；不触发真实扣费；
- 按阶段验证：入口展示 → 拉起收银台 → 支付/订阅结果 → App 状态刷新 → 到账/权益 → 流水/记录；
- 取消支付、余额不足、重复进入、恢复购买等分支能测则测；
- 测试价与 PRD 示例价不同、广告无填充/配置错误、测试订阅短周期续订等先标「环境行为/待确认」，有独立客户端证据再判 bug。

### 权限与系统弹窗

- 首次启动权限（通知/定位/存储/相机等）先用 `dump`/截图确认弹窗，再按用例选择允许/拒绝；
- 系统弹窗文本可能不完整或尺寸不同，必要时截图 + 坐标处理，并记录处理结果。

### 日志与崩溃

```bash
adb -s <SERIAL> logcat -c
# 复现问题后：
adb -s <SERIAL> logcat -d --pid=$(adb -s <SERIAL> shell pidof <APP_PACKAGE>)
```

日志仅作辅助证据；不要把包含 token、账号、手机号等敏感信息的日志写入仓库或报告。

## 5. Appium UiAutomator2（可选）

需要更稳定的元素定位或复杂手势时使用。安装与 caps 模板见 `skills/android-real-device-testing/references/android-appium-setup.md` 与 `templates/android_caps.example.json`。

## 6. 限制与排障

- `uiautomator dump` 在 WebView、Flutter、Canvas、自定义绘制或持续动画页面可能没有文本节点；用截图 + 坐标、content-desc 或 Appium 元素定位，并在报告里注明定位限制；
- `adb shell input text` 仅可靠支持 ASCII；中文/特殊字符使用 ASCII 测试数据、剪贴板/输入法方案或 Appium；
- 安全页面（支付密码、部分支付 SDK 页面）可能禁止截屏/读取，应标记阻塞，不尝试绕过；
- 常见 `adb` 报错与处理见 `skills/android-real-device-testing/references/android-appium-setup.md` 和 `skills/android-real-device-testing/SKILL.md`。
