# iOS 真机 UI 自动化

iOS 侧使用 Appium XCUITest + WebDriverAgent（WDA），由 `ios_ui.py` 封装会话与页面操作，由 `make-ios-caps.py` 生成推荐 caps。

## 1. 前置条件

完整步骤见 [macos-prerequisites.md](macos-prerequisites.md)。最小条件：

- macOS + Xcode（已启动并登录 Apple ID，有可用 Team ID）；
- iPhone 已连接、解锁、信任此电脑、开发者模式开启；
- Mac Automation Mode 允许无需认证（若系统有 `automationmodetool`）；
- Appium + `xcuitest` 驱动已安装；
- WDA 首次构建安装并已在 iPhone 信任开发者证书；
- 自动锁定设为「永不」，测试时保持解锁。

## 2. 启动顺序

```bash
# 终端 1：启动 Appium
appium --port 4723 --log-level info

# （可选）终端 2：设备连接解锁后启动 RemoteXPC 隧道
sudo appium driver run xcuitest tunnel-creation

# 终端 3：生成 caps
python3 skills/ios-real-device-testing/scripts/make-ios-caps.py \
  --udid <UDID> \
  --bundle-id <BUNDLE_ID> \
  --team-id <TEAM_ID> \
  --wda-bundle-id <WDA_BUNDLE_ID> \
  --out /tmp/ios_caps.json

# 创建会话
python3 skills/ios-real-device-testing/scripts/ios_ui.py session --caps /tmp/ios_caps.json
```

`make-ios-caps.py` 可选参数：`--app-path`（安装本地 .app/.ipa）、`--no-reset`（保留 App 数据与登录态）、`--signing-id`、`--out`。默认 caps 已包含：

- `useNewWDA: false`（不重装 WDA，避免证书信任重置）
- `newCommandTimeout: 3600`（避免空闲 60 秒会话被回收）
- `wdaLaunchTimeout / wdaConnectionTimeout: 300000`
- `allowProvisioningDeviceRegistration: true`

## 3. `ios_ui.py` 常用命令

| 命令 | 作用 | 示例 |
|---|---|---|
| `session` | 创建 Appium 会话并保存 session id（默认 `/tmp/ios_sid`） | `python3 .../ios_ui.py session --caps /tmp/ios_caps.json` |
| `delete-session` | 结束当前会话 | `python3 .../ios_ui.py delete-session` |
| `texts` | 打印可见元素文本/坐标 | `python3 .../ios_ui.py texts` |
| `find` | 按 label/name/value 查找 | `python3 .../ios_ui.py find "下一步" --contains` |
| `tap-text` | 按文本点击（精确优先，再包含匹配） | `python3 .../ios_ui.py tap-text "登录"` |
| `tap-xy` | 按坐标点击（pt） | `python3 .../ios_ui.py tap-xy 195 650` |
| `type` | 向当前 active element 输入 | `python3 .../ios_ui.py type "user@example.com"` |
| `set-text` | 按 accessibility id 定位并输入 | `python3 .../ios_ui.py set-text "email_field" "user@example.com"` |
| `clear` | 清空 active element | `python3 .../ios_ui.py clear` |
| `swipe` | 滑动手势 | `python3 .../ios_ui.py swipe 195 650 195 250 --ms 400` |
| `shot` | 保存截图 | `python3 .../ios_ui.py shot /tmp/ios-run/home.png` |
| `source` | 保存页面 XML | `python3 .../ios_ui.py source /tmp/ios-run/home.xml` |
| `alert` | 系统弹窗 text / accept / dismiss | `python3 .../ios_ui.py alert text` |
| `press` | 硬件键 home/volumeup/volumedown/action | `python3 .../ios_ui.py press home` |
| `wait` | 轮询直到文本出现在 page source | `python3 .../ios_ui.py wait "完成" --timeout 30` |

环境变量：`APPIUM_URL`（默认 `http://127.0.0.1:4723`）、`IOS_SID_FILE`（默认 `/tmp/ios_sid`）。

## 4. 会话生命周期

- **不要并发创建会话**；重建前先 `delete-session`，等几秒旧 `xcodebuild`/WDA 退出后再 `session`；
- 会话空闲超时会返回 `invalid session id`；默认已延长到 3600 秒，但长时间等待用户时仍应保持操作节奏；
- 首次会话构建/安装 WDA 较慢（10–25 秒或更久），不要中途取消；
- 若出现 `socket hang up`、`Connection was refused to port 8100`、`already in use by another session`，按 [ios-startup-pitfalls.md](ios-startup-pitfalls.md) 第 7 条处理。

## 5. 常见交互

### 系统弹窗（ATT/权限/支付结果）

系统弹窗属于 SpringBoard，不在 App 的 page source 中：

```bash
python3 .../ios_ui.py alert text
python3 .../ios_ui.py alert dismiss   # 或 accept
```

### 文本输入

部分驱动版本的 `mobile: type` 返回 `unknown method`；`ios_ui.py type` 已使用「tap 输入框 → GET active element → POST element/{id}/value」路径。优先用 `set-text <accessibility id> <text>` 精确定位输入框。输入验证码/密码后不要回显或写入证据。

### StoreKit 沙盒订阅/内购

1. 点击购买/订阅，等待 Apple `In-App Purchase` 面板；
2. **人工在 iPhone 上连按两下侧边键确认**（Appium `pressButton` 不支持侧边键）；
3. 成功出现 `You're all set / Your purchase was successful.`，用 `alert accept` 关闭；
4. 验证 App 内权益、到账、记录与管理订阅入口；
5. 页面/权益刷新可能延迟，先返回重进或等待同步再判断；沙盒地区价格差异属于环境行为。

### 截图与源码证据

```bash
python3 .../ios_ui.py shot /tmp/ios-run/01_home.png
python3 .../ios_ui.py source /tmp/ios-run/01_home.xml
```

关键状态保留「截图 + page source」双证据，命名包含序号/页面/动作/状态。

## 6. 排障

- 完整 16 条启动踩坑与解决：见 [ios-startup-pitfalls.md](ios-startup-pitfalls.md) 和 `skills/ios-real-device-testing/references/ios-appium-setup.md`；
- `xcodebuild failed with code 65` 时查看 Appium 日志和最新 xcresult：

```bash
find ~/Library/Developer/Xcode/DerivedData/WebDriverAgent-*/Logs/Test -maxdepth 1 -name '*.xcresult' -print
xcrun xcresulttool get test-results summary --path "<xcresult 路径>"
xcrun xcresulttool get test-results tests --path "<xcresult 路径>"
```

## 7. 能力边界

- 沙盒购买确认、Xcode 登录、首次证书信任、管理员开启 Automation Mode 需人工完成；
- 安全页面（支付密码等）可能无法读取/截屏，应标阻塞，不绕过系统限制；
- 无 RemoteXPC 隧道时部分高级能力受限，但基础点击/截图/取 XML 仍可用（Appium 回退 `appium-ios-device`）；
- 静态源码不代表部署版本，报告中区分真机实测与源码线索。
