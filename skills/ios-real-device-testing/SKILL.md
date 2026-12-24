---
name: ios-real-device-testing
description: iPhone 真机 UI 自动化与需求验收。用户已连接 iPhone，并提供 PRD、Figma/HTML/图片原型或测试用例，要求用 Appium/XCUITest/WebDriverAgent 做真机冒烟、完整测试、回归、证据采集与问题清单时使用。适用于任意 App，不绑定具体产品或商业化功能；不用于纯静态源码审计。
metadata:
  short-description: iPhone 真机 Appium/WDA UI 自动化、需求验收与排障
---

# iOS 真机测试

## 适用与输入

用户明确要求「iPhone/iOS 真机测试 / 按需求验证 iOS 实现 / 连上真机发需求和 UI 地址」时使用。默认范围是用户给出的全部需求与 UI 原型，而不是只跑几个冒烟点。

显式触发：`用 $ios-real-device-testing 跑 iPhone 真机测试`，或直接说「iPhone 真机已连，按这份 PRD 和 UI 地址完整测试」。

开测前按需收集：

- 设备：`xcrun devicectl list devices` 确认 iPhone 已连接；记录型号、iOS 版本、UDID。
- App：Bundle ID `<BUNDLE_ID>`（如 `com.example.app`）。
- 需求与 UI：PRD 文档/链接/文件；Figma、HTML 或图片原型。
- 环境与账号：测试环境、账号角色、登录方式（邮箱验证码/密码/第三方等）；账号与验证码只用于当次操作，不写入报告、记忆或仓库。
- 范围与跳过项：冒烟/全量/指定模块/回归；用户确认的跳过项与已知问题。

环境未就绪时，先使用 `mobile-ui-automation` 的 `scripts/doctor.sh` / `scripts/bootstrap-macos.sh`，并按 `references/ios-appium-setup.md` 处理需要人工完成的步骤（Xcode 登录、设备信任、Automation Mode、首次 WDA 信任）。

授权边界：默认只读测试并采集证据；不改仓库、不创建或关闭外部工单，除非用户明确要求；不产生真实扣费。

## 0. 启动前置检查与缺失项提示（强制）

开始任何设备操作前，先运行 `mobile-ui-automation` 的 `scripts/doctor.sh`（或按本节逐项检查），并先输出一个“前置检查”清单：已满足项标 ✅；缺失项标 ❌，并写明“为什么阻塞 + 用户需要执行的具体命令或 GUI 步骤 + 一次性/每次开测前”；建议项标 ⚠️ 并说明是否可回退。任何启动或建会话错误都必须映射到具体前置项后再报错，不能只输出泛化失败。

常见错误映射：

- `Timed out while enabling automation mode` / `xcodebuild exit 65` → Automation Mode 未开启：提示用户执行 `sudo /usr/bin/automationmodetool enable-automationmode-without-authentication`。
- WDA 签名/团队失败 → 提示用户在 Xcode → Settings（⌘,）→ Accounts 确认本机账号团队 ID，并让 caps 的 `xcodeOrgId` 使用该团队。
- 设备提示「不受信任的开发者」→ 提示用户在 iPhone：设置 → 通用 → VPN 与设备管理 → 信任开发者证书；caps 必须保持 `useNewWDA: false`。
- `No tunnel found` / `totalTunnels=0` → 设备解锁后重启 `sudo appium driver run xcuitest tunnel-creation`，并说明无隧道时可回退 `appium-ios-device`。
- Appium 未启动或无 `xcuitest` → 提示启动 `appium --port 4723 --log-level info`，用 `appium driver list --installed` 检查驱动。
- 设备未连接/锁屏 → 提示解锁并信任电脑，用 `xcrun devicectl list devices`、`xcrun devicectl device info details/lockState` 复核。
- 缺少账号、环境、PRD 或 UI 地址 → 直接向用户索要，不猜测；账号与验证码不写入报告、记忆或仓库。

## 1. 环境前置（关键项）

1. **Xcode 账号与团队**：Xcode → Settings（⌘,）→ Accounts 登录 Apple ID；`xcodeOrgId` 必须填本机账号实际拥有的 Team ID（免费 Personal Team 可用，证书通常 7 天有效）。
2. **Automation Mode**：`/usr/bin/automationmodetool` 应显示 `DOES NOT REQUIRE user authentication`；如提示需要认证，需管理员执行 `sudo /usr/bin/automationmodetool enable-automationmode-without-authentication`（可用 `osascript ... with administrator privileges` 弹框）。
3. **Appium 与 XCUITest 驱动**：`appium --port 4723 --log-level info`；`appium driver list --installed` 需包含 `xcuitest`。
4. **生成 caps**：优先使用仓库脚本：

```bash
python3 scripts/make-ios-caps.py \
  --udid <UDID> \
  --bundle-id <BUNDLE_ID> \
  --team-id <TEAM_ID> \
  --wda-bundle-id <WDA_BUNDLE_ID> \
  --out /tmp/ios_caps.json
```

`<WDA_BUNDLE_ID>` 使用唯一反向域名（如 `com.example.WebDriverAgentRunner`）。默认关键 caps：`useNewWDA: false`（避免重装 WDA 重置证书信任）、`newCommandTimeout: 3600`、`wdaLaunchTimeout/wdaConnectionTimeout: 300000`、`allowProvisioningDeviceRegistration: true`。

5. **首次 WDA 安装与信任**：首次建会话时构建/安装 WDA（可能 10–25 秒或更久，不要中途取消）；安装后到 iPhone「设置 → 通用 → VPN 与设备管理」信任开发者证书一次，之后保持 `useNewWDA: false` 复用。
6. **设备状态**：保持解锁、自动锁定设为「永不」；用 `xcrun devicectl device info lockState --device <UDID>` 确认 `passcodeRequired: false`。
7. **（可选）RemoteXPC 隧道**：设备连接解锁后执行 `sudo appium driver run xcuitest tunnel-creation`；`curl http://127.0.0.1:42314/remotexpc/tunnels` 中 `totalTunnels > 0` 为佳。无隧道时 Appium 可回退 `appium-ios-device`，基础 UI 自动化仍可用。

## 2. 会话与常用操作

```bash
python3 scripts/ios_ui.py session --caps /tmp/ios_caps.json
python3 scripts/ios_ui.py texts
python3 scripts/ios_ui.py find "下一步" --contains
python3 scripts/ios_ui.py tap-text "下一步"
python3 scripts/ios_ui.py tap-xy 195 650
python3 scripts/ios_ui.py type "user@example.com"
python3 scripts/ios_ui.py set-text "email_field" "user@example.com"
python3 scripts/ios_ui.py clear
python3 scripts/ios_ui.py swipe 195 650 195 250 --ms 400
python3 scripts/ios_ui.py shot /tmp/ios-run/01_home.png
python3 scripts/ios_ui.py source /tmp/ios-run/01_home.xml
python3 scripts/ios_ui.py alert text
python3 scripts/ios_ui.py alert accept
python3 scripts/ios_ui.py alert dismiss
python3 scripts/ios_ui.py wait "完成" --timeout 30
python3 scripts/ios_ui.py delete-session
```

会话生命周期规则：

- **不要并发建会话**。重建前先 `delete-session`，等几秒旧 `xcodebuild`/WDA 退出后再建；否则容易出现 `socket hang up`、`Connection was refused to port 8100`、`already in use by another session`。
- 空闲时不要超过 `newCommandTimeout`；已设为 3600 秒，但长时间等待用户/文档时仍应避免无意义重建。
- 系统弹窗（ATT/通知/定位/支付结果等）属于 SpringBoard，App 的 source 里通常找不到；用 `/alert/text`、`/alert/accept`、`/alert/dismiss`。
- `mobile: type` 在部分驱动版本返回 `unknown method`；`ios_ui.py type` 已改为「tap 输入框 → active element → POST value」。输入验证码/密码后不要回显。
- `press` 仅支持 home/volumeup/volumedown/action；侧边键确认（如 StoreKit 购买）需在手机上人工连按两下侧边键。
- 每次关键状态保留截图 + page source；证据目录如 `/tmp/ios-test-YYYYMMDD/`，文件名含页面/动作/状态。

## 3. 真机执行流程

1. 逐份读 PRD 与 UI 原型，抽取入口、字段、文案、按钮、状态、可见条件、交互、错误/取消/重试/回退、数据口径（以及范围内的埋点/多语言）。规则：功能逻辑以 PRD 文案为准，展示样式与交互以 UI 原型为准；冲突记录为差异。
2. 按 PRD 分组建验收清单；先跑核心冒烟，冒烟结论先同步用户，再完整覆盖。
3. 核心冒烟示例：登录 → 主入口 → 核心流程（支付/订阅/广告/兑换等如涉及）→ 状态刷新 → 到账/权益/记录 → 账号切换。
4. 阻塞处理：记录原因与证据，不停止；继续把其余可执行项完整测完；未覆盖项按原因分类。
5. 异常分支：取消、返回、重复进入、冷启动、切后台、弱网/断网、权限拒绝、余额不足、账号状态不符、订阅刷新延迟等。
6. 涉及 StoreKit 沙盒订阅/内购：Apple 购买面板需手机物理双击侧边键确认；成功后出现 `You're all set / Your purchase was successful.` 弹窗，可 `alert accept`；随后验证 App 权益、到账、记录与恢复购买。订阅后页面/权益可能延迟刷新，先返回重进或等待同步，再判断是否缺陷。沙盒地区价格与 PRD 示例价不同通常属环境行为。
7. 涉及 ATT/系统权限弹窗：先 `alert text` 读取再 `alert dismiss/accept`；不要假设弹窗在 App source 中。
8. 证据层级：真机实测 > 测试支付/测试环境 > 静态源码线索。本地仓库可能落后远端，引用源码时注明仅线索，不代表部署版本。

## 4. 结果与问题清单

用户未指定其他格式时，输出：

1. **测试基线**：设备/系统/分辨率、App 版本、环境、账号角色（匿名）、需求与 UI 来源、证据目录、源码/部署边界。
2. **分 PRD 覆盖表**：`测试项 | 结果 | 说明/证据`；结果用 ✅通过 / ⚠️部分通过或待确认 / ❌失败 / ⚠️阻塞 / ⏭️跳过。
3. **问题清单（每个需求三类问题，固定 7 列）**：
   - 先按需求分组，再在每个需求下固定分 `功能交互`、`埋点`、`多语言`；无问题的类别写「无问题」，不生成空表。
   - 固定 7 列：`验收项 | 平台 | 前置条件 | 步骤 | 问题现象 | 预期 | 证据`；不增加编号或优先级列。
   - `功能交互`：每个独立根因一行，一行一单，标题写具体根因；真机测试标题必须包含 `真机测试` 和 `【需求简称】`。
   - `埋点`：按「需求 × 端」拆；同一需求每个有问题的端各汇总一张表、各提一张 `埋点问题汇总` Bug（Android/iOS/H5 分开，不跨端合并）。同一端无论有多少个埋点问题都只提 1 张汇总单（数量不固定）；某端无问题不建空单。
   - `多语言`：按「需求 × 端」拆；同一需求每个有问题的端各汇总一张表、各提一张 `多语言问题汇总` Bug，不跨端合并。同一端无论有多少个多语言问题都只提 1 张汇总单（数量不固定）；与埋点分开，不互相合并。
   - 证据列必须附现象截图文件名/证据路径；静态推演或未运行项要明确写「静态/未覆盖」，不得伪装成真机结论。
   - 行级只写一个独立根因；环境阻塞/已知跳过/待确认单列说明，不混入已确认 bug；同时列出已有 Plane 工单查重结果。
4. **可提 Bug 摘要**：标题、优先级、根因、是否已被现有工单覆盖、建议负责人。
5. 如用户明确要求提单：先查重、确认负责人，再创建并回读核验；功能交互每个独立根因单独一张，埋点和多语言每个需求每个有问题的端各汇总一张；旧单确认被对应端汇总单覆盖并回读后再关闭，不重复建单；未获得确认前不创建、不修改、不关闭工单。

## 5. 常见故障速查

| 现象 | 根因 | 处理 |
|---|---|---|
| 每次测试后手机又提示「不受信任的开发者」 | `useNewWDA: true` 会卸载重装 WDA，信任被重置 | caps 改为 `useNewWDA: false`，重新信任一次证书后复用 |
| WDA 构建/签名失败，提示 team 不属于本机账号 | `xcodeOrgId` 不是当前 Xcode Accounts 登录 Apple ID 的团队 | 在 Xcode → Settings → Accounts 查看实际 Team ID 并填入 caps，开启 `allowProvisioningDeviceRegistration` |
| 「VPN 与设备管理 → 开发者 App」找不到 Apple Development | WDA 尚未成功安装（签名/构建未成功时不会有条目） | 先用正确团队完成一次 WDA 构建安装，再回来信任；可用 `xcrun devicectl device process launch --device <UDID> <WDA_BUNDLE_ID>.xctrunner` 验证 |
| 约 65 秒后 `Timed out while enabling automation mode`（xcodebuild exit 65） | Mac Automation Mode 未启用且需要认证 | `sudo automationmodetool enable-automationmode-without-authentication` |
| 终端执行 sudo 报 `sudo: a password is required` | 本机未配置免密/Touch ID sudo | 让用户在自己终端执行，或用 `osascript -e 'do shell script "..." with administrator privileges'` 弹管理员认证框 |
| 会话约 60 秒后 `invalid session id` | 默认 `newCommandTimeout` 为 60 秒 | caps 增加 `newCommandTimeout: 3600` |
| 重建会话后 `socket hang up` / 8100 refused / `already in use by another session` | 旧会话未结束就新建，清理旧 WDA 时杀掉复用进程 | 先 `delete-session`，等旧 xcodebuild 退出再建；不要并发建会话；必要时重启 Appium |
| `No tunnel found ... Falling back to appium-ios-device` / 注册表 `totalTunnels=0` | RemoteXPC 隧道未创建或启动过早；devicectl 隧道与其不是同一注册表 | 设备解锁后重启 `sudo appium driver run xcuitest tunnel-creation`；无隧道回退仍可做基础 UI 自动化 |
| `mobile: type` 返回 `unknown method` | 当前驱动未实现该扩展命令 | 先 tap 输入框，再 GET active element 并 POST value（`ios_ui.py type` 已处理） |
| ATT/系统弹窗在 App source 里找不到 | 弹窗属于 SpringBoard，不属于 App 进程 | `ios_ui.py alert text` 读取，再 `alert accept` 或 `alert dismiss` |
| 登录入口与预期不符（如「使用用户名登录」其实是密码登录） | 不同 App 的验证码入口位置不同 | 先看登录页所有入口（如「更多登录方式」/「使用邮箱登录」）；不要假定入口名称，按实际 UI 与用户指定方式登录 |
| StoreKit 购买面板无法用 Appium 确认 | 沙盒购买需手机物理双击侧边键；Appium pressButton 不支持侧边键 | 请用户在手机上连按两下侧边按钮；成功后 `alert accept` 关闭系统成功弹窗 |
| 订阅成功后页面仍显示「加入/开通」 | 页面/服务端同步不是即时刷新 | 返回重进或等待同步；用「已购内容/管理订阅/恢复购买」等入口确认权益已生效；不要仅凭瞬间状态判 bug |
| 设备锁屏/自动锁导致操作失败 | 锁屏后 WDA 无法操作 | 测试前自动锁定设为「永不」；`xcrun devicectl device info lockState --device <UDID>` 确认解锁 |
| 首次会话创建较慢（10–25 秒或更久） | 首次需构建/安装 WDA | 正常现象；`wdaLaunchTimeout/wdaConnectionTimeout` 设 300000，不要中途取消 |
| `xcodebuild failed with code 65`（泛化错误） | 签名/信任/Automation Mode/会话冲突均可能 | 看 Appium 日志具体报错 + 最新 xcresult：`find ~/Library/Developer/Xcode/DerivedData/WebDriverAgent-*/Logs/Test -maxdepth 1 -name '*.xcresult'`，`xcrun xcresulttool get test-results summary --path "<路径>"` |

完整 16 条踩坑过程、证据与推荐排查顺序见 `references/ios-appium-setup.md`。

## 参考

- `references/ios-appium-setup.md`：Xcode 签名、WDA、Automation Mode、caps 模板、RemoteXPC 隧道、xcresult、StoreKit 沙盒与本次 16 条完整踩坑清单。
- `scripts/ios_ui.py`：Appium HTTP 会话与 UI 操作封装。
- 仓库 `docs/ios-startup-pitfalls.md`：踩坑清单文档版；`docs/requirement-testing-workflow.md`：通用需求测试流程。
