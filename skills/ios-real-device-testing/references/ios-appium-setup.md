# iOS 真机 Appium/XCUITest 环境搭建与排障

适用：iPhone 真机 + Appium XCUITest + WebDriverAgent。本文不绑定具体 App；命令中的 `<UDID>`、`<BUNDLE_ID>`、`<TEAM_ID>`、`<WDA_BUNDLE_ID>` 按实际值替换。

实测环境（2026-12-18）：iPhone 12 / iOS 26.6 / Xcode 26.3 / Appium 3.9.1 / macOS。不同 iOS/Xcode/Appium 版本可能有差异，排障思路通用。

## 1. 设备连接与检查

```bash
xcrun devicectl list devices
xcrun devicectl device info details --device <UDID>
xcrun devicectl device info lockState --device <UDID>
```

- 状态应为 connected；`developerModeStatus: enabled`；`pairingState: paired`。
- `lockState` 应为 `passcodeRequired: false`、`unlockedSinceBoot: true`。测试时保持屏幕常亮/解锁（建议把自动锁定设为「永不」）。
- 若显示 unavailable / pairing 未完成：重新插线、解锁手机并点「信任此电脑」，开启开发者模式后再试。

## 2. Xcode 账号与 WDA 签名

1. Xcode → Settings（⌘,）→ Accounts → `+` → 登录 Apple ID。
2. 查看团队：选中账号可看到团队列表。免费个人团队（Personal Team）即可用于签名 WDA；公司团队优先。
   - 常见错误：caps 里 `xcodeOrgId` 填了本机账号没有的团队 → 构建/签名失败。必须选本机账号实际拥有的 Team ID。
3. WDA 项目位置（Appium 自带）：
   `~/.appium/node_modules/appium-xcuitest-driver/node_modules/appium-webdriveragent/WebDriverAgent.xcodeproj`
4. 让 Appium 自动签名构建时，caps 使用：
   - `appium:xcodeOrgId`: `<TEAM_ID>`
   - `appium:xcodeSigningId`: `Apple Development`
   - `appium:updatedWDABundleId`: `<WDA_BUNDLE_ID>`，例如 `com.example.WebDriverAgentRunner`（产物为 `com.example.WebDriverAgentRunner.xctrunner`）
   - `appium:allowProvisioningDeviceRegistration`: `true`
5. 也可手动 `xcodebuild` 构建（用于验证签名）：

```bash
xcodebuild build-for-testing \
  -project ~/.appium/node_modules/appium-xcuitest-driver/node_modules/appium-webdriveragent/WebDriverAgent.xcodeproj \
  -scheme WebDriverAgentRunner \
  -destination "id=<UDID>" \
  -derivedDataPath ~/Library/Developer/Xcode/DerivedData/WebDriverAgent-<hash> \
  DEVELOPMENT_TEAM=<TEAM_ID> \
  PRODUCT_BUNDLE_IDENTIFIER=<WDA_BUNDLE_ID>.xctrunner
```

免费个人团队的描述文件通常 7 天有效，过期后需重新签名（并重新信任）。

## 3. 手机信任证书

iPhone：设置 → 通用 → VPN 与设备管理 → 找到对应开发者 App → 信任。

- 只需信任一次；**前提是后续不再重装 WDA**。
- 如果 Appium caps 里带 `useNewWDA: true`，每次会话会卸载重装 WDA，信任会被重置，表现为「每次点完允许，下一次又提示不受信任」。
- 正确做法：caps 设 `useNewWDA: false`，手动信任一次后持续复用同一个 WDA 安装。

## 4. Mac Automation Mode（最常见的卡点）

检查：

```bash
/usr/bin/automationmodetool
```

未配置时输出：

```text
Automation Mode is disabled.
This device requires user authentication to enable Automation Mode.
```

此时 xcodebuild 执行 UI 测试会在约 60–65 秒后失败：

```text
The test runner failed to initialize for UI testing. (Underlying Error: Timed out while enabling automation mode.)
xcodebuild exited with code '65'
```

一次性开启（需要本机管理员密码）：

```bash
sudo automationmodetool enable-automationmode-without-authentication
```

成功标志：

```text
Automation Mode is disabled.
This device DOES NOT REQUIRE user authentication to enable Automation Mode.
```

「Automation Mode is disabled」指尚未启用；下次 Xcode/xcodebuild 运行测试时会自动启用，不再需要认证。

可选：弹出管理员认证框输入密码：

```bash
osascript -e 'do shell script "/usr/bin/automationmodetool enable-automationmode-without-authentication" with administrator privileges'
```

如需还原：

```bash
sudo automationmodetool disable-automationmode-without-authentication
```

## 5. Appium 与 caps

```bash
appium --port 4723 --log-level info
appium driver list --installed   # 确认 xcuitest 已安装
```

推荐用仓库脚本生成 caps（避免手填错误）：

```bash
python3 scripts/make-ios-caps.py \
  --udid <UDID> \
  --bundle-id <BUNDLE_ID> \
  --team-id <TEAM_ID> \
  --wda-bundle-id <WDA_BUNDLE_ID> \
  --out /tmp/ios_caps.json
```

caps 结构示例（也可从 `templates/ios_caps.example.json` 复制）：

```json
{
  "capabilities": {
    "alwaysMatch": {
      "platformName": "iOS",
      "appium:automationName": "XCUITest",
      "appium:udid": "<UDID>",
      "appium:bundleId": "<BUNDLE_ID>",
      "appium:xcodeOrgId": "<TEAM_ID>",
      "appium:xcodeSigningId": "Apple Development",
      "appium:updatedWDABundleId": "<WDA_BUNDLE_ID>",
      "appium:usePrebuiltWDA": false,
      "appium:useNewWDA": false,
      "appium:allowProvisioningDeviceRegistration": true,
      "appium:wdaLaunchTimeout": 300000,
      "appium:wdaConnectionTimeout": 300000,
      "appium:newCommandTimeout": 3600,
      "appium:showXcodeLog": true
    }
  }
}
```

关键项说明：

- `useNewWDA: false`：不卸载重装 WDA → 手机信任不被重置。
- `newCommandTimeout: 3600`：默认 60 秒空闲会回收会话（读文档/等支付时极易掉线）。
- `usePrebuiltWDA: false`：允许首次按需构建；WDA 已安装后 `useNewWDA: false` 会复用。
- `wdaLaunchTimeout / wdaConnectionTimeout`：首次构建较慢，给足 300 秒。
- `allowProvisioningDeviceRegistration`：自动把设备注册进描述文件。

创建会话（或 `python3 scripts/ios_ui.py session --caps /tmp/ios_caps.json`）：

```bash
curl -sS -m 300 -X POST http://127.0.0.1:4723/session \
  -H 'Content-Type: application/json' -d @/tmp/ios_caps.json -o /tmp/ios_session.json
```

首次会话通常 10–25 秒（构建/安装 WDA 时可能更久）；会话创建成功后 WDA 常驻，后续重建会更快。

### 会话生命周期注意

- 不要在上一个会话的 WDA 仍运行时直接创建新会话：新会话可能复用旧 WDA，旧会话清理时又把 WDA 杀掉 → `socket hang up` / `Connection was refused to port 8100`。
- 需要重建时：先 `DELETE /session/{id}`（`ios_ui.py delete-session`），等几秒让旧 xcodebuild 退出，再 `POST /session`。
- 若已卡死：重启 Appium server，或结束残留 `xcodebuild` / 设备上的 `WebDriverAgentRunner-Runner` 进程后重试。
- 组合使用 `newCommandTimeout: 3600`，避免 60 秒空闲堆出大量重建。

## 6. RemoteXPC 隧道（推荐但非绝对必需）

设备已连接并解锁后，另开终端执行：

```bash
sudo appium driver run xcuitest tunnel-creation
```

查看注册表：

```bash
curl -s http://127.0.0.1:42314/remotexpc/tunnels
```

`totalTunnels > 0`、有该设备 UDID 条目即正常。注意事项：

- 必须在设备已连接且解锁后启动；脚本只在启动时扫描一次设备，启动后不再扫描。
- 若返回 `{"tunnels":{},"metadata":{"totalTunnels":0}}`：Ctrl-C 结束进程，确认设备在线后重启。
- 没有隧道时 Appium 日志会出现 `No tunnel found for device ... Falling back to appium-ios-device`，以及 `RemoteXPC ... Connection was refused to port 8100` 噪声日志；实测基础 UI 自动化（截图/点击/取 XML）仍可正常工作。
- 有隧道时 RemoteXPC 的崩溃日志、部分高级能力更完整。

## 7. 常见报错与 xcresult 排查

查看最近一次 xcodebuild 结果：

```bash
find ~/Library/Developer/Xcode/DerivedData/WebDriverAgent-*/Logs/Test -maxdepth 1 -name '*.xcresult' -print
xcrun xcresulttool get test-results summary --path "<xcresult 路径>"
xcrun xcresulttool get test-results tests --path "<xcresult 路径>"
```

| 报错 / 现象 | 根因 | 处理 |
|---|---|---|
| `The test runner failed to initialize for UI testing. (Underlying Error: Timed out while enabling automation mode.)`，exit 65 | Mac Automation Mode 关闭且需要认证 | `sudo automationmodetool enable-automationmode-without-authentication` |
| 每次测试后「不受信任的开发者」重现 | `useNewWDA: true` 重装 WDA | 改 `useNewWDA: false`，重新信任一次 |
| 约 60 秒后 `invalid session id` | 默认 newCommandTimeout | 设 `newCommandTimeout: 3600` |
| 会话创建成功但立刻 `socket hang up` / port 8100 refused | 旧会话清理杀掉复用的 WDA；或 WDA 未真正在 8100 监听 | 先结束旧会话/xcodebuild；重试新建会话；仍失败则重启 Appium |
| `No tunnel found`、`totalTunnels=0` | 隧道未创建/启动过早 | 设备解锁后重启 `tunnel-creation`；或忽略并使用回退 |
| `Unable to launch WebDriverAgent. Original error: xcodebuild failed with code 65` | 构建/签名/信任/Automation Mode 任一环失败 | 看 Appium 日志中的 xcodebuild 错误与 xcresult summary 定位 |
| 证书/描述文件错误 | 团队 ID 错误、设备 UDID 未注册、描述文件过期（个人团队通常 7 天） | 核对 `xcodeOrgId`、设备 UDID；重新签名并信任 |
| `mobile: type` unknown method | 驱动未实现 | 先 tap 输入框，GET active element，再 POST value |
| 系统弹窗（ATT/权限）点不到 | 属于 SpringBoard，不在 App source | 用 `/alert/text`，再 `/alert/accept` 或 `/alert/dismiss` |
| StoreKit 沙盒确认框无法点 | 需物理双击侧边键 | 人工在手机上连按两下侧边按钮 |

## 8. StoreKit 沙盒订阅/内购（通用）

- 手机需登录 Apple 沙盒账号（设置 → App Store 或开发者沙盒账号）。
- 点击订阅/购买后弹出 `In-App Purchase` 面板：
  - 商品与价格按实际 App/地区显示；
  - 文案：`For testing purposes only. You will not be charged for confirming this purchase.`（具体以系统展示为准）；
  - 底部：`通过侧边按钮确认` / `Confirm with Side Button`。
- 确认方式：**人工在 iPhone 上连按两下侧边按钮**（Appium `mobile: pressButton` 仅支持 home/音量键，无法按侧边键；HID Indigo 需 iOS 26+ 且 RemoteXPC 隧道，未验证）。
- 成功后系统弹窗 `You're all set / Your purchase was successful.` → 点 OK → 回到 App。
- 订阅完成后权益验证：个人/会员页状态、订阅页、设置里的管理订阅入口、钱包/会员页、到账记录。页面可能不立即刷新，先返回重进或等待同步。
- 沙盒价格随地区不同，与 PRD 示例价不同通常属于环境行为；测试订阅短周期自动续订、取消/恢复购买要单独记录。

## 9. 手机端整理清单

```text
[ ] 数据线已连接、已信任此电脑
[ ] 开发者模式已开启
[ ] Xcode Accounts 已登录 Apple ID，有可用团队
[ ] WDA 已签名安装（updatedWDABundleId=<WDA_BUNDLE_ID>）
[ ] iPhone 设置 → 通用 → VPN 与设备管理 已信任证书
[ ] Mac Automation Mode 显示 DOES NOT REQUIRE user authentication
[ ] Appium 4723 已启动
[ ] caps: useNewWDA=false, newCommandTimeout=3600
[ ] （可选）tunnel-creation 已启动，totalTunnels>0
[ ] 设备解锁、屏幕常亮
[ ] 测试账号与备用账号已准备（登录方式按用户提供）
[ ] Apple 沙盒账号已登录（涉及订阅/内购时）
```

## 10. 本次实测踩坑完整清单（按发生顺序）

> 来源：2026-12-18 iPhone 12 / iOS 26.6 / Xcode 26.3 / Appium 3.9.1 从零打通 WDA 会话的完整记录；已去除具体 App、团队与账号信息，可迁移到任意 App。

1. **Xcode 团队选错，WDA 构建失败**
   - 现象：WDA 构建/签名失败；日志提示 team 不属于本机账号（曾误填另一个 Apple ID 的团队 ID）。
   - 根因：`xcodeOrgId` 必须是当前 Xcode → Settings → Accounts 登录 Apple ID 实际拥有的团队。
   - 解决：重新选择本机账号的团队，caps 填该 Team ID，并开启 `allowProvisioningDeviceRegistration: true`。
   - 说明：免费个人团队可用，但描述文件通常 7 天有效。

2. **「VPN 与设备管理」里找不到 Apple Development**
   - 现象：按路径进入「设置 → 通用 → VPN 与设备管理 → 开发者 App」找不到可信任的 Apple Development 条目。
   - 根因：WDA 还没有成功安装到设备（签名/构建未成功时不会出现条目）。
   - 解决：先用正确团队完成一次 WDA 构建安装（`xcodebuild build-for-testing ...` 或 Appium 建会话），再回该页面信任。安装并信任后可验证：`xcrun devicectl device process launch --device <UDID> <WDA_BUNDLE_ID>.xctrunner` → `Launched application`。

3. **每次测试后证书信任被重置，反复提示「不受信任的开发者」**
   - 根因：Appium caps 带 `useNewWDA: true` 时，每次会话卸载重装 WDA，手机信任随之失效。
   - 解决：caps 改为 `useNewWDA: false`，手动信任一次证书，之后复用同一 WDA 安装，不再重置。

4. **`Timed out while enabling automation mode`（xcodebuild exit 65）**
   - 现象：xcodebuild 跑约 60–65 秒后失败：`The test runner failed to initialize for UI testing. (Underlying Error: Timed out while enabling automation mode.)`；`/usr/bin/automationmodetool` 显示需要用户认证。
   - 根因：Mac 的 Automation Mode 未启用且需要管理员认证；Appium/CLI 场景下无法完成认证 → 超时。
   - 解决：`sudo automationmodetool enable-automationmode-without-authentication`；验证 `automationmodetool` 输出 `This device DOES NOT REQUIRE user authentication to enable Automation Mode.`（`Automation Mode is disabled` 表示尚未启用，下次 Xcode 运行测试会自动启用，无需认证）。

5. **`sudo: a password is required`**
   - 根因：本机没有免密 sudo / 未开 Touch ID sudo。
   - 解决：让用户在自己终端执行，或 `osascript -e 'do shell script "/usr/bin/automationmodetool enable-automationmode-without-authentication" with administrator privileges'` 弹管理员认证框，用户在 Mac 上输入开机密码。

6. **空闲 60 秒后 `invalid session id`**
   - 根因：`newCommandTimeout` 默认 60 秒，读文档/等支付时没有命令 → 会话被回收。
   - 解决：caps 增加 `appium:newCommandTimeout: 3600`。

7. **重建会话后 `socket hang up` / `Connection was refused to port 8100`**
   - 现象：新建会话后，第一次 `source`/操作就失败；Appium 日志有 `Session ... is starting on udid ..., which is already in use by another session ... Terminating the obsolete session`，随后旧会话清理把 WDA/xcodebuild 杀掉，而新会话复用了该 WDA。
   - 根因：旧会话未正常结束就新建会话。
   - 解决：先 `DELETE /session/{id}`（`ios_ui.py delete-session`），等几秒旧 xcodebuild 退出后再建；不要并发建会话；必要时重启 Appium 或结束残留 xcodebuild / 设备上的 `WebDriverAgentRunner-Runner` 进程。

8. **隧道注册表 0 条：`No tunnel found ... Falling back to appium-ios-device`**
   - 现象：`sudo appium driver run xcuitest tunnel-creation` 进程在跑，但 `curl http://127.0.0.1:42314/remotexpc/tunnels` 返回 `tunnels:{}`、`totalTunnels:0`；同时 `xcrun devicectl device info details` 里 `tunnelState: connected`。
   - 根因：devicectl 的隧道是 CoreDevice 自己的，不等于 Appium 的 RemoteXPC 隧道注册表；tunnel-creation 仅在启动时扫描一次设备，启动时设备未就绪或之后断开都不会再扫描。
   - 解决：确认手机已连接且解锁后，重启 `sudo appium driver run xcuitest tunnel-creation`；再看注册表。无隧道时 Appium 回退 `appium-ios-device`，实测截图/点击/取 XML 等基础 UI 自动化仍正常。

9. **ATT 跟踪授权弹窗挡住页面，App source 找不到**
   - 现象：首启弹窗「允许 <App> 跟踪你在其他公司的 App 和网站上的活动吗？/ 要求 App 不跟踪 / 允许」，但 `source` 里没有该弹窗元素。
   - 根因：系统弹窗属于 SpringBoard，不属于 App 进程。
   - 解决：用 `GET /session/{id}/alert/text` 读取，`POST /session/{id}/alert/dismiss`（要求 App 不跟踪）或 `/alert/accept`；`ios_ui.py alert text|accept|dismiss` 已封装。

10. **登录入口选错：「使用用户名登录」不等于邮箱验证码**
    - 现象：点「使用用户名登录」进入账号+密码页，不是邮箱验证码。
    - 解决：先枚举登录页的入口，邮箱验证码通常在「更多登录方式」→「使用邮箱登录」；首次登录可能有服务条款确认弹窗。不同 App 文案与入口不同，以当次实际 UI 与用户指定登录方式为准。
    - 补充：若输入框由 accessibility id 定位（如登录页邮箱框），优先用 `ios_ui.py set-text <name> <text>`；若用 active element 输入需先 tap 输入框。

11. **`mobile: type` 报 `unknown method: Method is not implemented`**
    - 根因：当前 XCUITest 驱动未实现该扩展命令。
    - 解决：先 tap 输入框；`GET /session/{sid}/element/active` 取 active element id；`POST /session/{sid}/element/{eid}/value` 发送文本。`ios_ui.py type` 已按此实现（另有 `set-text <元素name> <文本>`）。

12. **StoreKit 订阅面板无法由 Appium 确认**
    - 现象：点订阅/购买后弹出 Apple `In-App Purchase` 面板（`For testing purposes only. You will not be charged for confirming this purchase.`，底部「通过侧边按钮确认」）。
    - 根因：沙盒订阅需物理双击侧边键；Appium `mobile: pressButton` 仅支持 home/音量键。
    - 解决：请用户在 iPhone 上连按两下侧边按钮；成功后系统弹窗 `You're all set / Your purchase was successful.`，用 `ios_ui.py alert accept` 点 OK。

13. **订阅成功后订阅页仍显示「加入/开通」**
    - 根因：页面/服务端同步不是即时刷新。
    - 解决：返回重进或等待同步再判断；用「已购内容 / 管理订阅 / 恢复购买」等入口确认订阅已生效。不要仅凭这一瞬间判 bug（可记待确认）。

14. **测试中途手机锁屏/自动锁**
    - 解决：测试前把 iPhone 自动锁定设为「永不」；用 `xcrun devicectl device info lockState --device <UDID>` 确认 `passcodeRequired:false`、`unlockedSinceBoot:true`。

15. **首次会话较慢**
    - 现象：第一次建会话需构建/安装 WDA，约 10–25 秒或更久。
    - 处理：`wdaLaunchTimeout/wdaConnectionTimeout` 给 300000；保持 `showXcodeLog: true` 观察进度，不要中途取消。

16. **`xcodebuild failed with code 65`（泛化错误）**
    - 根因：签名/信任/Automation Mode/会话冲突都可能返回 65。
    - 解决：看 Appium 日志中 xcodebuild 的具体报错，并查最新 xcresult：

```bash
find ~/Library/Developer/Xcode/DerivedData/WebDriverAgent-*/Logs/Test -maxdepth 1 -name '*.xcresult' -print
xcrun xcresulttool get test-results summary --path "<xcresult 路径>"
xcrun xcresulttool get test-results tests --path "<xcresult 路径>"
```

**推荐排查顺序**：设备连接/解锁 → Xcode 账号与团队 → WDA 安装并信任 → `automationmodetool` 状态 → Appium caps（`useNewWDA:false`、`newCommandTimeout:3600`）→ 建会话；失败看 xcodebuild 日志 + xcresult。
