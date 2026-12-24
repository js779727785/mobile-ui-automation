---
name: mobile-ui-automation
description: Android/iOS 真机 UI 自动化统一入口。用于新电脑准备真机自动化环境（检查/安装依赖、生成 iOS caps）、或在 Android/iPhone 上按 PRD 与 UI 原型执行通用需求测试时路由到对应平台 skill；适用于任意 App，不绑定具体产品或商业化需求。
metadata:
  short-description: Android/iOS 真机自动化环境准备、平台路由与通用需求测试
---

# Mobile UI Automation（Android + iOS）

## 适用场景

- 新电脑第一次准备 Android/iOS 真机自动化：检查缺什么、安装 Appium/driver、生成 iOS caps、指导 Xcode/设备/信任等人工步骤。
- 用户只给了「需求文档 + UI 原型 + 平台（Android/iOS）」：完成环境检查后，路由到平台 skill 执行冒烟、全量测试、证据采集与结果输出。
- 同时涉及 Android 和 iOS：分别执行并分别输出覆盖表与问题清单，不混用两端结论。

不用于纯静态源码审计；没有设备时不要把静态代码检查说成真机验证。

## 1. 环境检查与准备

脚本（位于本 skill 的 `scripts/`）：

- `bash scripts/doctor.sh`：只检查，输出 `[OK] / [ACTION] / [FAIL]`、Appium 驱动、设备连接、Automation Mode、tunnel 与 skill 安装状态。
- `bash scripts/bootstrap-macos.sh`：安装/验证 macOS 依赖（Homebrew 的 `node`、`android-platform-tools`，npm 全局 `appium`，Appium drivers `uiautomator2`、`xcuitest`）；支持 `--check`、`--dry-run`、`--android-only`、`--ios-only`。
- 仓库根目录 `./install.sh`：bootstrap + 安装 Codex skills + doctor（`--skills-only` / `--bootstrap-only` / `--check` / `--force` / `--link`）。
- iOS skill 的 `scripts/make-ios-caps.py`：按 UDID/Bundle ID/Team ID 生成 `/tmp/ios_caps.json`；不要手抄错误团队或租户信息。

执行顺序：

1. 先运行 `doctor.sh`，把 `[FAIL]`（缺少工具/驱动）与 `[ACTION]`（需要人工完成的步骤）分开；后续任何启动或建会话错误都要映射回具体 `[FAIL]`/`[ACTION]` 项，明确告诉用户还差什么、需要执行什么，不能只报泛化失败。
2. 能自动安装的用 `bootstrap-macos.sh` 或 `./install.sh`；不能自动化的必须在结果里列明并请用户完成：
   - Xcode 从 App Store 安装并首次启动、Xcode → Settings → Accounts 登录 Apple ID、确认 Team ID；
   - iPhone USB 连接、解锁、信任此电脑、开启开发者模式；首次安装 WDA 后信任开发者证书；
   - Mac Automation Mode 若要求认证：`sudo /usr/bin/automationmodetool enable-automationmode-without-authentication`（或 `osascript ... with administrator privileges`，需用户输入管理员密码）；
   - App Store 沙盒购买确认需人工双击侧边键；Android USB 调试 RSA 授权需手机确认。
3. 不要为了通过环境检查去猜测/伪造 Team ID、账号、设备或支付结果。

## 2. 平台路由

- **Android**：读取/使用 `$android-real-device-testing`（同仓库 `skills/android-real-device-testing/SKILL.md`）。ADB 路径不依赖 Appium；核心工具 `scripts/adb_ui.py`。
- **iOS**：读取/使用 `$ios-real-device-testing`（同仓库 `skills/ios-real-device-testing/SKILL.md`）。Appium XCUITest + WDA；核心工具 `scripts/ios_ui.py` 与 `scripts/make-ios-caps.py`。
- 两端都做时：先各自完成环境检查，再按平台分别跑冒烟与全量；不要把 Android 的通过项直接当作 iOS 通过。

开测前确认（缺失且影响执行时再问）：

- 平台、设备/模拟器、App 包名或 Bundle ID；
- 需求来源（PRD 文档/链接/文件）与 UI 原型（Figma/HTML/图片）；
- 环境、账号角色与登录方式（账号/验证码只在当次使用，不写报告或仓库）；
- 测试范围（冒烟/全量/回归/指定模块）与已知跳过项；
- 是否允许写外部工单；未获明确确认前只输出结果与拟提 Bug 清单。

## 3. 通用需求测试流程

1. **验收基线**：逐份抽取 PRD 与 UI 原型，按模块建覆盖表；功能逻辑以 PRD 文案为准，展示样式/交互以 UI 原型为准；冲突记录为差异，不静默取一。
2. **冒烟优先**：先跑主链路（登录 → 主入口 → 核心流程 → 状态刷新/到账/权益 → 账号切换），冒烟结论先同步用户。
3. **阻塞不停止**：环境/数据/账号导致的阻塞记录原因与证据，继续跑可执行项；未覆盖项按原因分类，不编造结果。
4. **完整覆盖**：正常、异常、边界、取消/返回/重试/重进/冷启动/切后台、权限、账号状态切换；涉及支付/广告时按测试卡/沙盒/测试配置执行，区分环境行为与真实缺陷。
5. **证据**：每个关键状态保留截图 + UI XML/source；命名包含页面/动作/状态；区分真机实测、测试环境验证、静态源码线索；静态源码不代表部署版本。
6. **输出**：
   - 测试基线（设备/系统/分辨率、App 版本、环境、匿名账号角色、需求与 UI 来源、证据目录、源码/部署边界）；
   - 分 PRD 覆盖表（✅通过/⚠️部分/❌失败/⚠️阻塞/⏭️跳过）；
   - 问题清单：未指定格式时用 9 列 `# | 平台 | 优先级 | 问题/事件 | 复现步骤 | 当前现象 | 预期 | 影响 | 源码定位`，一行一根因，P0→P3；若用户要求按需求分 3 类问题，则每个需求固定分 `功能交互`、`埋点`、`多语言`，统一使用 7 列 `验收项 | 平台 | 前置条件 | 步骤 | 问题现象 | 预期 | 证据`，无问题的类别写「无问题」、不生成空表；
   - 可提 Bug 摘要与提单：如用户明确要求提单，先查重、确认负责人、再创建并回读验证，禁止未确认就创建或关闭工单。功能交互每个独立根因单独 1 张；埋点和多语言各按「需求 × 端」汇总，每个有问题的端每类各 1 张汇总 Bug（Android/iOS/H5 分开，不跨端合并，两类也不互相合并；同一端多个同类问题仍只 1 张，某端无问题不建空单）。真机 Bug 标题带「真机测试」；旧单仅在被对应端新汇总单覆盖全部原始条目并回读确认后，按授权关闭。

## 4. 安全与边界

- 账号邮箱、密码、验证码、token、Cookie、签名凭据不得写入报告、skill、记忆或仓库。
- 不绕过系统安全限制（支付密码、安全键盘、锁屏、企业 MDM 等）；无法操作时标阻塞。
- 不产生真实扣费；仅使用沙盒/测试卡/测试环境配置。
- 不修改仓库或设备上的业务数据，除非用户明确授权并在范围内。
- 真机结果优先于静态源码；本地仓库可能落后远端，引用时注明 SHA/分支与边界。

## 参考

- 仓库 `docs/capabilities.md`：能力总览与可选扩展能力。
- 仓库 `docs/macos-prerequisites.md`：macOS 双端前置依赖完整步骤。
- 仓库 `docs/requirement-testing-workflow.md`：通用需求验收流程与报告模板。
- 平台 skill：`../android-real-device-testing/SKILL.md`、`../ios-real-device-testing/SKILL.md`。
