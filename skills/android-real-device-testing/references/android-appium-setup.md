# Android 真机自动化环境搭建与排障

适用：Android 真机或模拟器 + ADB（基础 UI 辅助）+ 可选 Appium UiAutomator2。与具体 App 解耦，命令中的 `<APP_PACKAGE>`、`<SERIAL>` 按实际值替换。

## 1. 设备连接与检查

1. 手机开启「开发者选项 → USB 调试」（部分厂商还需开启「USB 安装」「USB 调试（安全设置）」）。
2. USB 连接 Mac/PC，解锁手机并允许 RSA 指纹授权。
3. 检查设备：

```bash
adb devices -l
```

正常输出示例：`<SERIAL> device product:... model:...`。

- `unauthorized`：解锁手机重新接受授权，或撤销 USB 调试授权后重连。
- `offline`：重新插线/换线，`adb kill-server && adb devices`。
- 空列表：检查数据线是否支持数据传输、驱动/Android Studio platform-tools 是否安装。

常用设备信息：

```bash
adb -s <SERIAL> shell getprop ro.product.model
adb -s <SERIAL> shell getprop ro.build.version.release
adb -s <SERIAL> shell getprop ro.build.version.sdk
adb -s <SERIAL> shell wm size
adb -s <SERIAL> shell dumpsys package <APP_PACKAGE> | grep -E 'versionName|versionCode'
adb -s <SERIAL> shell dumpsys window | grep -E 'mCurrentFocus|mFocusedApp'
```

## 2. 基础操作（无需 Appium）

`skills/android-real-device-testing/scripts/adb_ui.py` 封装了常用操作：

- `devices`：列出设备。
- `info --pkg <APP_PACKAGE>`：设备型号/Android 版本/分辨率/包版本。
- `dump --out <file.xml>`：`uiautomator dump` 并打印文本/描述与点击中心。
- `texts`：仅打印可见文本/描述。
- `find <text> [--exact]`：查找文本/描述节点。
- `tap-text <text> [--exact] [--nth N]`：按文本/描述点击。
- `tap <x> <y>`：按坐标点击。
- `shot <file.png>`：截图。
- `type <text>`：输入 ASCII 文本。
- `key <back|home|enter|delete|power|code>`：发送按键。
- `swipe <x1> <y1> <x2> <y2> [--duration ms]`：滑动。
- `toast-tap <x> <y> <prefix>`：点击后连续截图抓取短暂 toast/提示。

启动/停止 App 的常用 adb 命令：

```bash
adb -s <SERIAL> shell monkey -p <APP_PACKAGE> -c android.intent.category.LAUNCHER 1
adb -s <SERIAL> shell am force-stop <APP_PACKAGE>
```

日志辅助定位：

```bash
adb -s <SERIAL> logcat -c
# 复现问题后：
adb -s <SERIAL> logcat -d --pid=$(adb -s <SERIAL> shell pidof <APP_PACKAGE>)
```

已知限制：

- `adb shell input text` 只可靠支持 ASCII，空格需转义；中文/特殊字符建议使用 ASCII 测试数据、剪贴板/输入法方案或 Appium。
- `uiautomator dump` 在 WebView、Flutter、Canvas、自定义绘制或持续动画页面可能拿不到文本节点；此时结合截图、content-desc、坐标点击与 Appium。
- 安全页面（支付密码、部分银行/支付 SDK）可能禁止截屏或无障碍读取，按阻塞记录，不要绕过系统安全限制。
- `toast-tap` 只能抓取视觉上出现的 toast；Android 高版本自定义 toast 可能不在系统 toast 层，需靠截图/日志确认。

## 3. Appium UiAutomator2（可选）

ADB 辅助已能满足大量真机验收；需要更稳定的元素定位、复杂手势或跨设备会话时使用 Appium。

安装与启动：

```bash
npm install -g appium
appium driver install uiautomator2
appium driver list --installed
appium --port 4723 --log-level info
```

caps 模板见仓库 `templates/android_caps.example.json`。关键项：

```json
{
  "capabilities": {
    "alwaysMatch": {
      "platformName": "Android",
      "appium:automationName": "UiAutomator2",
      "appium:udid": "<SERIAL>",
      "appium:appPackage": "<APP_PACKAGE>",
      "appium:appActivity": "<APP_ACTIVITY>",
      "appium:noReset": true,
      "appium:newCommandTimeout": 3600
    }
  }
}
```

查询启动 Activity：

```bash
adb -s <SERIAL> shell cmd package resolve-activity --brief <APP_PACKAGE>
```

创建/结束会话：

```bash
curl -sS -X POST http://127.0.0.1:4723/session \
  -H 'Content-Type: application/json' -d @/tmp/android_caps.json

curl -sS -X DELETE http://127.0.0.1:4723/session/<SESSION_ID>
```

## 4. 常见故障与排查

| 现象 | 根因 | 处理 |
|---|---|---|
| `adb: no devices/emulators found` | 未连接、未开 USB 调试或驱动问题 | 重插线、解锁、允许 USB 调试；必要时 `adb kill-server && adb devices` |
| `device unauthorized` | 手机未确认 RSA 授权 | 解锁并在弹窗点允许；不行则撤销 USB 调试授权后重连 |
| `more than one device/emulator` | 多设备 | 使用 `--serial <SERIAL>` 或 `adb -s <SERIAL>` |
| `uiautomator dump failed` | 锁屏、动画、页面卡顿或系统限制 | 保持亮屏解锁，等待界面稳定后重试；改用截图 + 坐标/Appium |
| 文本找不到 | WebView/Canvas/Flutter 或 desc 不同 | 检查原始 XML 的 `content-desc`；用截图/坐标或 Appium 定位 |
| 输入中文失败 | `input text` 仅支持 ASCII | 使用 ASCII 测试账号/文本或剪贴板/输入法/Appium |
| 界面与预期不一致但被弹窗挡住 | 权限、更新、系统弹窗未处理 | 先处理弹窗（`dump` 查看文本或截图），再继续业务断言 |
| App 闪退/白屏 | 崩溃、网络、缓存或版本不匹配 | 抓 `logcat`、截图与当前 Activity；记录版本与环境后判断 |
| `INSTALL_FAILED_UPDATE_INCOMPATIBLE` | 新包签名与原包不一致 | 确认是否需要卸载旧包（会清数据，需用户确认），再安装匹配签名包 |
| Google Play 测试支付无响应/价格不同 | 测试账号未加入测试轨道、地区价差 | 核对测试账号/轨道与 Play 测试卡；价格差异标环境行为 |

## 5. 开测检查清单

```text
[ ] adb 已安装且在 PATH 中
[ ] adb devices 显示设备 device（非 unauthorized/offline）
[ ] 已记录设备型号、Android 版本、分辨率
[ ] 已确认目标 App 包名与版本
[ ] 已安装并登录目标 App，或准备好安装包
[ ] 屏幕解锁、自动锁屏时间调长/常亮
[ ] 已确认需求文档、UI 原型、测试账号角色与跳过项
[ ] 证据目录已创建（截图 + UI XML）
[ ] 涉及支付/广告时已确认测试卡/沙盒/广告配置
[ ] 如用 Appium：server 已启动、uiautomator2 已安装、caps 已按设备生成
```

## 6. 实测验证说明

本仓库的 ADB 脚本已在 macOS + 真实 Android 设备上完成设备识别、UI dump、按文本点击、截图与输入等基础操作验证。不同厂商 ROM、Android 版本与 App 技术栈可能带来差异，按本文的排障路径逐项确认，不要仅凭一次失败直接判定 App 缺陷。
