# Mobile UI Automation（Android + iOS）

面向 Codex 的 Android / iOS 真机 UI 自动化能力仓库：把「前置依赖安装 → 设备/会话准备 → 按需求执行真机测试 → 证据采集 → 结果与问题清单」做成可复用的技能、脚本和文档。

不绑定具体 App、具体产品或某一次商业化需求；换一台电脑克隆本仓库后，可按文档安装依赖与 Codex skills，然后直接用自然语言让 Codex 跑各个需求。

## 能力概览

- **统一环境准备**：`doctor.sh` 体检、`bootstrap-macos.sh` 安装/验证 macOS 依赖（Node、adb、Appium、UiAutomator2、XCUITest）。
- **Android 真机**：基于 ADB 的 `adb_ui.py`，支持设备信息、UI XML dump、按文本/描述点击、截图、输入、按键、滑动、toast 连拍；可选 Appium UiAutomator2。
- **iOS 真机**：基于 Appium XCUITest + WebDriverAgent 的 `ios_ui.py` 与 `make-ios-caps.py`，覆盖会话管理、元素查找/点击/输入、系统弹窗（SpringBoard alert）、截图与 page source；包含 WDA 签名、Automation Mode、RemoteXPC 隧道、StoreKit 沙盒与 16 条实测踩坑。
- **需求验收工作流**：PRD/UI 基线 → 核心冒烟 → 全量覆盖 → 截图 + XML/source 双证据 → 固定 9 列问题清单 → 可选工单查重/提单。
- **Codex skills**：`mobile-ui-automation`（入口/路由）、`android-real-device-testing`、`ios-real-device-testing`，可一键安装到 `~/.codex/skills`。
- **模板**：iOS/Android caps 模板、测试报告模板、问题清单模板。

## 快速开始（新电脑）

> iOS 自动化需要 macOS + Xcode；Android 的 ADB 能力在 macOS/Linux 均可使用，本仓库的一键脚本面向 macOS。

```bash
git clone git@github.com:js779727785/mobile-ui-automation.git
cd mobile-ui-automation
./install.sh
```

`./install.sh` 依次执行：安装/检查依赖 → 安装缺失的 Codex skills（不会覆盖已有同名 skill）→ 运行环境体检。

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
- [macOS 双端前置依赖](docs/macos-prerequisites.md)
- [Android 真机 UI 自动化](docs/android-ui-automation.md)
- [iOS 真机 UI 自动化](docs/ios-ui-automation.md)
- [iOS 启动踩坑完整清单（16 条）](docs/ios-startup-pitfalls.md)
- [通用需求测试工作流](docs/requirement-testing-workflow.md)
- [相关/扩展能力（飞书、Figma、工单、埋点等）](docs/related-capabilities.md)
- [安全与能力边界](docs/security-and-limits.md)

## 仓库结构

```text
.
├── AGENTS.md                         # 给 Codex 的仓库内工作约定
├── install.sh                        # 一键：bootstrap + 安装 skills + doctor
├── scripts/
│   ├── install-skills.sh             # 安装/更新 Codex skills
│   └── validate-repo.sh              # 语法、JSON、skill 与脱敏自检
├── skills/
│   ├── mobile-ui-automation/         # 统一入口 + bootstrap/doctor 脚本
│   ├── android-real-device-testing/  # Android skill + adb_ui.py
│   └── ios-real-device-testing/      # iOS skill + ios_ui.py + make-ios-caps.py
├── templates/                        # caps / 报告 / 问题清单模板
└── docs/                             # 能力、前置依赖、平台与工作流文档
```

## 设计原则与边界

- **通用化**：示例使用 `<APP_PACKAGE>`、`<BUNDLE_ID>`、`<TEAM_ID>`、`<UDID>` 等占位符，不包含特定产品默认值、内部地址或人员信息。
- **无凭据**：不保存账号邮箱、密码、验证码、token、Cookie 或签名凭据。
- **真机优先**：真机实测 > 测试环境/沙盒支付 > 静态源码线索；静态源码不代表部署版本。
- **必须人工的步骤会明确标出**：Xcode 账号登录、证书信任、管理员认证、StoreKit 侧边键确认、Android RSA 授权等不会被脚本伪造或绕过。
- **只读测试**：未获用户明确确认，不创建/修改/关闭外部工单，不产生真实扣费。

## 开发与校验

修改 skill 或脚本后运行：

```bash
./scripts/validate-repo.sh
```

该脚本检查 bash/python 语法、JSON、skill frontmatter 与敏感/产品专属字符串。
