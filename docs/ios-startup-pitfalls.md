# iOS 启动踩坑完整清单（16 条）

来源：2026-12-18 在 iPhone 12 / iOS 26.6 / Xcode 26.3 / Appium 3.9.1 上从零打通 WDA 会话的完整记录。已去除具体 App、团队与账号信息，可按占位符迁移到任意 App。

同一份内容也固化在 `skills/ios-real-device-testing/references/ios-appium-setup.md` 与 `skills/ios-real-device-testing/SKILL.md` 的故障速查表中。

## 快速索引

| # | 问题 | 一句话解决 |
|---|---|---|
| 1 | Xcode 团队选错，WDA 构建失败 | `xcodeOrgId` 用当前 Xcode 账号实际拥有的 Team ID |
| 2 | 「VPN 与设备管理」找不到 Apple Development | 先成功安装一次 WDA，再回来信任 |
| 3 | 证书信任每次被重置 | `useNewWDA: false` |
| 4 | `Timed out while enabling automation mode`（exit 65） | `sudo automationmodetool enable-automationmode-without-authentication` |
| 5 | `sudo: a password is required` | 用户终端执行或用 `osascript ... with administrator privileges` |
| 6 | 空闲 60 秒 `invalid session id` | `newCommandTimeout: 3600` |
| 7 | `socket hang up` / 8100 refused / already in use | 先 `delete-session`，等旧进程退出再建，不并发 |
| 8 | `No tunnel found` / `totalTunnels=0` | 设备解锁后重启 `tunnel-creation`；可回退 `appium-ios-device` |
| 9 | ATT/系统弹窗 source 找不到 | 用 `/alert/text` 与 `/alert/accept|dismiss` |
| 10 | 登录入口选错（用户名登录≠邮箱验证码） | 先枚举登录页入口，邮箱验证码常在其他登录方式里 |
| 11 | `mobile: type` unknown method | 先 tap 输入框，再用 active element 的 value 接口 |
| 12 | StoreKit 购买面板无法用 Appium 确认 | 人工在 iPhone 上连按两下侧边键 |
| 13 | 订阅成功后页面仍显示「加入/开通」 | 返回重进/等待同步，用已购内容或管理订阅确认 |
| 14 | 测试中途锁屏 | 自动锁定设为永不，保持解锁 |
| 15 | 首次会话较慢 | 给足 300 秒超时，不要中途取消 |
| 16 | `xcodebuild failed with code 65` 泛化报错 | 看 Appium 日志具体错误 + 最新 xcresult |

## 详细清单

### 1. Xcode 团队选错，WDA 构建失败

- **现象**：WDA 构建/签名失败；日志提示 team 不属于本机账号（曾误填另一个 Apple ID 的团队 ID）。
- **根因**：`xcodeOrgId` 必须是当前 Xcode → Settings → Accounts 登录 Apple ID 实际拥有的团队。
- **解决与验证**：重新选择本机账号的团队，caps 填该 Team ID，并开启 `allowProvisioningDeviceRegistration: true`。免费个人团队可用，但描述文件通常 7 天有效。

### 2. 「VPN 与设备管理」里找不到 Apple Development

- **现象**：按路径进入「设置 → 通用 → VPN 与设备管理 → 开发者 App」找不到可信任的 Apple Development 条目。
- **根因**：WDA 还没有成功安装到设备（签名/构建未成功时不会出现条目）。
- **解决与验证**：先用正确团队完成一次 WDA 构建安装（`xcodebuild build-for-testing ...` 或 Appium 建会话），再回该页面信任。安装并信任后可验证：`xcrun devicectl device process launch --device <UDID> <WDA_BUNDLE_ID>.xctrunner` → `Launched application`。

### 3. 每次测试后证书信任被重置，反复提示「不受信任的开发者」

- **根因**：Appium caps 带 `useNewWDA: true` 时，每次会话卸载重装 WDA，手机信任随之失效。
- **解决与验证**：caps 改为 `useNewWDA: false`，手动信任一次证书，之后复用同一 WDA 安装，不再重置。

### 4. `Timed out while enabling automation mode`（xcodebuild exit 65）

- **现象**：xcodebuild 跑约 60–65 秒后失败：`The test runner failed to initialize for UI testing. (Underlying Error: Timed out while enabling automation mode.)`；`/usr/bin/automationmodetool` 显示需要用户认证。
- **根因**：Mac 的 Automation Mode 未启用且需要管理员认证；Appium/CLI 场景下无法完成认证 → 超时。
- **解决与验证**：`sudo automationmodetool enable-automationmode-without-authentication`；验证 `automationmodetool` 输出 `This device DOES NOT REQUIRE user authentication to enable Automation Mode.`（`Automation Mode is disabled` 表示尚未启用，下次 Xcode 运行测试会自动启用，无需认证）。

### 5. `sudo: a password is required`

- **根因**：本机没有免密 sudo / 未开 Touch ID sudo。
- **解决与验证**：让用户在自己终端执行，或：

```bash
osascript -e 'do shell script "/usr/bin/automationmodetool enable-automationmode-without-authentication" with administrator privileges'
```

用户在 Mac 上输入开机密码后，再用 `/usr/bin/automationmodetool` 确认状态。

### 6. 空闲 60 秒后 `invalid session id`

- **根因**：`newCommandTimeout` 默认 60 秒，读文档/等支付时没有命令 → 会话被回收。
- **解决与验证**：caps 增加 `appium:newCommandTimeout: 3600`。

### 7. 重建会话后 `socket hang up` / `Connection was refused to port 8100`

- **现象**：新建会话后，第一次 `source`/操作就失败；Appium 日志有 `Session ... is starting on udid ..., which is already in use by another session ... Terminating the obsolete session`，随后旧会话清理把 WDA/xcodebuild 杀掉，而新会话复用了该 WDA。
- **根因**：旧会话未正常结束就新建会话。
- **解决与验证**：先 `DELETE /session/{id}`（`ios_ui.py delete-session`），等几秒旧 xcodebuild 退出后再建；不要并发建会话；必要时重启 Appium 或结束残留 xcodebuild / 设备上的 `WebDriverAgentRunner-Runner` 进程。

### 8. 隧道注册表 0 条：`No tunnel found ... Falling back to appium-ios-device`

- **现象**：`sudo appium driver run xcuitest tunnel-creation` 进程在跑，但 `curl http://127.0.0.1:42314/remotexpc/tunnels` 返回 `tunnels:{}`、`totalTunnels:0`；同时 `xcrun devicectl device info details` 里 `tunnelState: connected`。
- **根因**：devicectl 的隧道是 CoreDevice 自己的，不等于 Appium 的 RemoteXPC 隧道注册表；tunnel-creation 仅在启动时扫描一次设备，启动时设备未就绪或之后断开都不会再扫描。
- **解决与验证**：确认手机已连接且解锁后，重启 `sudo appium driver run xcuitest tunnel-creation`；再看注册表。无隧道时 Appium 回退 `appium-ios-device`，实测截图/点击/取 XML 等基础 UI 自动化仍正常。

### 9. ATT 跟踪授权弹窗挡住页面，App source 找不到

- **现象**：首启弹窗「允许 <App> 跟踪你在其他公司的 App 和网站上的活动吗？/ 要求 App 不跟踪 / 允许」，但 `source` 里没有该弹窗元素。
- **根因**：系统弹窗属于 SpringBoard，不属于 App 进程。
- **解决与验证**：用 `GET /session/{id}/alert/text` 读取，`POST /session/{id}/alert/dismiss`（要求 App 不跟踪）或 `/alert/accept`；`ios_ui.py alert text|accept|dismiss` 已封装。

### 10. 登录入口选错：「使用用户名登录」不等于邮箱验证码

- **现象**：点「使用用户名登录」进入账号+密码页，不是邮箱验证码。
- **解决与验证**：先枚举登录页的入口，邮箱验证码通常在「更多登录方式」→「使用邮箱登录」；首次登录可能有服务条款确认弹窗。不同 App 文案与入口不同，以当次实际 UI 与用户指定登录方式为准。若输入框由 accessibility id 定位，优先用 `ios_ui.py set-text <name> <text>`。

### 11. `mobile: type` 报 `unknown method: Method is not implemented`

- **根因**：当前 XCUITest 驱动未实现该扩展命令。
- **解决与验证**：先 tap 输入框；`GET /session/{sid}/element/active` 取 active element id；`POST /session/{sid}/element/{eid}/value` 发送文本。`ios_ui.py type` 已按此实现（另有 `set-text <元素name> <文本>`）。

### 12. StoreKit 订阅面板无法由 Appium 确认

- **现象**：点订阅/购买后弹出 Apple `In-App Purchase` 面板（`For testing purposes only. You will not be charged for confirming this purchase.`，底部「通过侧边按钮确认」）。
- **根因**：沙盒订阅需物理双击侧边键；Appium `mobile: pressButton` 仅支持 home/音量键。
- **解决与验证**：请用户在 iPhone 上连按两下侧边按钮；成功后系统弹窗 `You're all set / Your purchase was successful.`，用 `ios_ui.py alert accept` 点 OK。

### 13. 订阅成功后订阅页仍显示「加入/开通」

- **根因**：页面/服务端同步不是即时刷新。
- **解决与验证**：返回重进或等待同步再判断；用「已购内容 / 管理订阅 / 恢复购买」等入口确认订阅已生效。不要仅凭这一瞬间判 bug（可记待确认）。

### 14. 测试中途手机锁屏/自动锁

- **解决与验证**：测试前把 iPhone 自动锁定设为「永不」；用 `xcrun devicectl device info lockState --device <UDID>` 确认 `passcodeRequired:false`、`unlockedSinceBoot:true`。

### 15. 首次会话较慢

- **现象**：第一次建会话需构建/安装 WDA，约 10–25 秒或更久。
- **处理**：`wdaLaunchTimeout/wdaConnectionTimeout` 给 300000；保持 `showXcodeLog: true` 观察进度，不要中途取消。

### 16. `xcodebuild failed with code 65`（泛化错误）

- **根因**：签名/信任/Automation Mode/会话冲突都可能返回 65。
- **解决与验证**：看 Appium 日志中 xcodebuild 的具体报错，并查最新 xcresult：

```bash
find ~/Library/Developer/Xcode/DerivedData/WebDriverAgent-*/Logs/Test -maxdepth 1 -name '*.xcresult' -print
xcrun xcresulttool get test-results summary --path "<xcresult 路径>"
xcrun xcresulttool get test-results tests --path "<xcresult 路径>"
```

## 推荐排查顺序

1. 设备连接/解锁/开发者模式/信任此电脑；
2. Xcode 账号与 Team ID 是否匹配；
3. WDA 是否成功安装并信任证书；
4. `/usr/bin/automationmodetool` 是否无需用户认证；
5. Appium caps：`useNewWDA: false`、`newCommandTimeout: 3600`、超时 300000；
6. 只保留一个会话，先 `delete-session` 再重建；
7. 仍失败：看 Appium 日志中 xcodebuild 具体错误 + 最新 xcresult（必要时重启 Appium / 清理残留 xcodebuild）。
