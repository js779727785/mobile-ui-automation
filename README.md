# Mobile UI Automation（Android + iOS）

面向 Codex 的 Android / iOS 真机 UI 自动化能力仓库：把「前置依赖安装 → 设备/会话准备 → 按需求执行真机测试 → 证据采集 → 结果与问题清单」做成可复用的技能、脚本和文档。

不绑定具体 App、具体产品或某一次商业化需求；换一台电脑克隆本仓库后，可按文档安装依赖与 Codex skills，然后直接用自然语言让 Codex 跑各个需求。

## 能力概览

- **统一环境准备**：`doctor.sh` 体检、`bootstrap-macos.sh` 安装/验证 macOS 依赖（Node、adb、Appium、UiAutomator2、XCUITest）。
- **Android 真机**：基于 ADB 的 `adb_ui.py`，支持设备信息、UI XML dump、按文本/描述点击、截图、输入、按键、滑动、toast 连拍；可选 Appium UiAutomator2。
- **iOS 真机**：基于 Appium XCUITest + WebDriverAgent 的 `ios_ui.py` 与 `make-ios-caps.py`，覆盖会话管理、元素查找/点击/输入、系统弹窗（SpringBoard alert）、截图与 page source；包含 WDA 签名、Automation Mode、RemoteXPC 隧道、StoreKit 沙盒与 16 条实测踩坑。
- **需求验收工作流**：PRD/UI 基线 → 核心冒烟 → 全量覆盖 → 截图 + XML/source 双证据 → 问题清单（默认 9 列；需求验收三类模式 7 列）→ 可选工单查重/提单（功能交互逐根因、埋点/多语言按需求 × 端汇总）。
- **Codex skills（9 个）**：3 个平台/环境技能 + 6 个需求测试、埋点审计与 Plane 流程技能，可一键安装到 `~/.codex/skills`。
- **模板**：iOS/Android caps 模板、测试报告模板、问题清单模板。

## 内置 Codex skills

| 类别 | Skill | 作用 |
|---|---|---|
| 平台/环境 | `mobile-ui-automation` | 统一入口、环境体检/依赖安装、Android/iOS 路由 |
| 平台/环境 | `android-real-device-testing` | ADB 真机操作、证据采集、Android 需求验收 |
| 平台/环境 | `ios-real-device-testing` | Appium XCUITest/WDA 真机操作、iOS 需求验收 |
| 测试流程 | `remaining-issues-report` | 剩余问题/查漏补缺的固定 9 列输出与范围账本 |
| 测试流程 | `audit-requirement-implementation` | 按最新远程分支做需求实现审计与复测 |
| 测试流程 | `neotest-tracking-gap-audit` | 埋点静态审计；显式要求时接外部日志适配器做运行时核验 |
| 测试流程 | `feishu-bugs-to-plane` | 飞书问题表/缺陷清单整理、查重并转为 Plane Bug |
| 测试流程 | `plane-bug-check` | Plane 工单查询、汇总、评论、复测核验与状态检查 |
| 测试流程 | `plane-bug-retest-automation` | Plane 复测自动化与范围/账本校验 |

默认同步到公开仓库的 6 个技能是后 6 个流程技能；3 个平台/环境技能需要显式 `--only` 同步，避免通用平台文档被业务机器上的定制内容覆盖。

## 快速开始（新电脑）

> iOS 自动化需要 macOS + Xcode；Android 的 ADB 能力在 macOS/Linux 均可使用，本仓库的一键脚本面向 macOS。

```bash
git clone git@github.com:js779727785/mobile-ui-automation.git
cd mobile-ui-automation
./install.sh
```

`./install.sh` 依次执行：安装/检查依赖 → 安装缺失的 9 个 Codex skills（不会覆盖已有同名 skill）→ 运行环境体检。

常用参数：

```bash
./install.sh --check                 # 只体检，不改环境
./install.sh --skills-only           # 只安装 Codex skills
./install.sh --skills-only --link    # 以软链接安装，git pull 后自动生效
./install.sh --ios-only --dry-run    # 只查看 iOS 依赖将执行什么
```

安装后把设备连上，按 `[ACTION]` 提示完成必须人工操作的一次性步骤（Xcode 登录 Apple ID 与团队、iPhone 信任电脑/WDA 证书、Mac Automation Mode 管理员认证、Android USB 调试授权），再运行：

```bash
bash skills/mobile-ui-automation/scripts/doctor.sh
```

看到 `STATUS: READY` 即可开始。

### 仅安装或更新 skills

```bash
./scripts/install-skills.sh --dest "${CODEX_HOME:-$HOME/.codex}/skills"
./scripts/install-skills.sh --link          # git pull 后自动更新
./scripts/install-skills.sh --force         # 备份后替换已有同名 skill
```

Plane 相关能力需要本机配置；仓库只保留模板 `config/plane.env.example`，token 单独保存在本地且不入库。详见 [运行时输入与本地配置](docs/runtime-inputs.md)。

### 从本机 Codex skills 同步回仓库

```bash
./scripts/sync-codex-skills.sh --dry-run    # 只预览脱敏后的同步计划
./scripts/sync-codex-skills.sh --check      # 检查仓库是否与脱敏源一致
./scripts/sync-codex-skills.sh --stage /tmp/skill-sync-review  # 输出到仓库外供人工复核
./scripts/sync-codex-skills.sh --apply      # 写入新文件/未变化文件并自动校验
./scripts/sync-codex-skills.sh --apply --force  # 人工确认差异并审查后覆盖已有文件
./scripts/sync-codex-skills.sh --apply --force --only android-real-device-testing
```

同步器会移除邮箱、本机路径、日期、非公开 URL、UUID、飞书 ID、工单号、验证码及可配置的私有词；发现硬密钥或脱敏后仍有残留时直接阻断。已有仓库文件与脱敏源不一致时，`--apply` 默认拒绝覆盖，必须先 `--stage` 复核差异，再用 `--force` 明确确认；避免内部默认值覆盖人工泛化的能力实现。私有 denylist 只保存在本机（默认 `${CODEX_HOME:-~/.codex}/private/skill-sync-denylist.txt`），不会写入仓库或输出内容。

## 用 Codex 跑需求

在 Codex 中直接使用已安装的 skill（首次安装后请新开一个对话）：

```text
用 $mobile-ui-automation 检查我电脑的 Android/iOS 真机自动化环境，缺的依赖帮我装好。
```

```text
用 $android-real-device-testing 按这份 PRD 和 UI 原型在已连接的 Android 真机上测试：
PRD: <链接/文件>  UI: <Figma/HTML/图片>  App 包名: <APP_PACKAGE>
先跑核心冒烟并同步结论，再完整测试，最后输出覆盖表和问题清单。
```

```text
用 $ios-real-device-testing 按这份 PRD 和 UI 原型在已连接的 iPhone 上测试：
PRD: <链接/文件>  UI: <Figma/HTML/图片>  Bundle ID: <BUNDLE_ID>
先跑核心冒烟并同步结论，再完整测试，最后输出覆盖表和问题清单。
```

登录账号、验证码、环境、账号角色、跳过项等按当次对话提供；不要写进仓库、报告或记忆。

测试流程技能可按需调用，例如：

```text
用 $audit-requirement-implementation 按最新需求文档和远程 dev 分支排查实现问题；
用 $remaining-issues-report 按固定 9 列契约汇总剩余问题。
```

```text
用 $feishu-bugs-to-plane 把这份飞书问题表按需求 × 端查重并转换为 Plane Bug；
确认前只输出拟建清单，不创建或关闭工单。
```

## 直接使用脚本

Android（ADB 辅助）：

```bash
python3 skills/android-real-device-testing/scripts/adb_ui.py devices
python3 skills/android-real-device-testing/scripts/adb_ui.py info --pkg com.example.app
python3 skills/android-real-device-testing/scripts/adb_ui.py dump --out /tmp/run/home.xml
python3 skills/android-real-device-testing/scripts/adb_ui.py tap-text "下一步"
python3 skills/android-real-device-testing/scripts/adb_ui.py shot /tmp/run/home.png
```

iOS（Appium XCUITest）：

```bash
# 终端 1：启动 Appium
appium --port 4723 --log-level info

# 生成 caps
python3 skills/ios-real-device-testing/scripts/make-ios-caps.py \
  --udid <UDID> --bundle-id <BUNDLE_ID> --team-id <TEAM_ID> \
  --out /tmp/ios_caps.json

# 建会话并操作
python3 skills/ios-real-device-testing/scripts/ios_ui.py session --caps /tmp/ios_caps.json
python3 skills/ios-real-device-testing/scripts/ios_ui.py texts
python3 skills/ios-real-device-testing/scripts/ios_ui.py tap-text "下一步"
python3 skills/ios-real-device-testing/scripts/ios_ui.py shot /tmp/run/home.png
python3 skills/ios-real-device-testing/scripts/ios_ui.py delete-session
```

## 文档导航

- [能力总览](docs/capabilities.md)
- [快速开始与 Codex 用法](docs/getting-started.md)
- [运行时输入与本地配置](docs/runtime-inputs.md)
- [macOS 双端前置依赖](docs/macos-prerequisites.md)
- [Android 真机 UI 自动化](docs/android-ui-automation.md)
- [iOS 真机 UI 自动化](docs/ios-ui-automation.md)
- [iOS 启动踩坑完整清单（16 条）](docs/ios-startup-pitfalls.md)
- [通用需求测试工作流](docs/requirement-testing-workflow.md)
- [相关/扩展能力与外部依赖](docs/related-capabilities.md)
- [安全与能力边界](docs/security-and-limits.md)

## 仓库结构

```text
.
├── AGENTS.md                         # 给 Codex 的仓库内工作约定
├── install.sh                        # 一键：bootstrap + 安装 skills + doctor
├── config/
│   ├── plane.env.example             # Plane 本地配置模板（不含真实值）
│   └── tracking.env.example          # 埋点运行时外部适配器配置模板
├── scripts/
│   ├── install-skills.sh             # 安装/更新 Codex skills
│   ├── sync-codex-skills.sh          # 从 Codex skills 脱敏同步到本仓库
│   └── validate-repo.sh              # 语法、JSON、skill 与敏感信息自检
├── skills/
│   ├── mobile-ui-automation/         # 统一入口 + bootstrap/doctor 脚本
│   ├── android-real-device-testing/  # Android skill + adb_ui.py
│   ├── ios-real-device-testing/      # iOS skill + ios_ui.py + make-ios-caps.py
│   ├── remaining-issues-report/      # 剩余问题固定输出契约
│   ├── audit-requirement-implementation/ # 需求实现审计
│   ├── neotest-tracking-gap-audit/   # 埋点审计与外部适配器接口
│   ├── feishu-bugs-to-plane/         # 飞书问题转 Plane
│   ├── plane-bug-check/              # Plane 查询/汇总/复测脚本
│   └── plane-bug-retest-automation/  # Plane 自动复测流程
├── templates/                        # caps / 报告 / 问题清单模板
└── docs/                             # 能力、前置依赖、平台与工作流文档
```

## 设计原则与边界

- **通用化**：示例使用 `<APP_PACKAGE>`、`<BUNDLE_ID>`、`<TEAM_ID>`、`<UDID>` 等占位符，不包含特定产品默认值、内部地址或人员信息。
- **无凭据**：不保存账号邮箱、密码、验证码、token、Cookie 或签名凭据。
- **公开仓库脱敏**：同步脚本先替换再阻断残留，私有 denylist、本机配置、截图/日志和密钥文件均不入库；脱敏只替换具体值，不删减技能流程、脚本能力或安全闸门。
- **真机优先**：真机实测 > 测试环境/沙盒支付 > 静态源码线索；静态源码不代表部署版本。
- **必须人工的步骤会明确标出**：Xcode 账号登录、证书信任、管理员认证、StoreKit 侧边键确认、Android RSA 授权等不会被脚本伪造或绕过。
- **只读测试**：未获用户明确确认，不创建/修改/关闭外部工单，不产生真实扣费。

## 开发与校验

修改 skill 或脚本后运行：

```bash
./scripts/sync-codex-skills.sh --dry-run
./scripts/validate-repo.sh
```

`validate-repo.sh` 检查 bash/python 语法、JSON、skill frontmatter、公开 URL/邮箱、本机路径、UUID、飞书 ID、工单号、验证码、硬密钥及敏感/生成文件；`sync-codex-skills.sh --apply` 会在写入后自动运行该校验。
