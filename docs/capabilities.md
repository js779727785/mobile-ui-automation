# 能力总览

本仓库把 Android / iOS 真机 UI 自动化、需求验收、埋点审计和 Plane 流程拆成可复用的 Codex skills、脚本、模板和文档。目标不是服务某一个具体需求，而是让任意新电脑克隆后，都能完成「环境准备 → 设备会话 → 按需求测试 → 证据与报告 → 可选提单/复测」。

## 内置 Codex skills（9 个）

| 类别 | Skill | 核心能力 | 必要输入/外部依赖 |
|---|---|---|---|
| 平台/环境 | `mobile-ui-automation` | 统一入口；依赖体检/安装；Android/iOS 路由；caps 生成指引 | macOS/设备；按平台提供 App 标识 |
| 平台/环境 | `android-real-device-testing` | ADB UI dump、点击、输入、截图、toast 连拍；Android 需求验收 | `adb`、Android 真机/模拟器、包名 |
| 平台/环境 | `ios-real-device-testing` | Appium XCUITest/WDA 会话、点击/输入、系统弹窗、截图/page source | macOS、Xcode、iPhone、Bundle ID、Team ID、UDID |
| 测试流程 | `remaining-issues-report` | 剩余问题/查漏补缺固定 9 列输出、范围账本、发现对账、证据边界 | 测试/审计结果；如写 Plane 需 Plane 配置 |
| 测试流程 | `audit-requirement-implementation` | 按最新远程分支审计需求实现；功能/埋点/多语言联合验收；复测 | PRD/UI 来源、仓库与分支映射、可选 Plane 配置 |
| 测试流程 | `neotest-tracking-gap-audit` | 埋点静态审计、覆盖闸门、需求×端汇总；显式要求时做运行时日志核验 | 需求/跟踪表、远程源码；运行时模式需外部追踪适配器与日志查询脚本 |
| 测试流程 | `feishu-bugs-to-plane` | 读取飞书问题表/报告，按七列或九列整理、查重、生成 Plane Bug 草稿并回读 | 飞书读取能力、Plane 配置、用户确认的负责人 |
| 测试流程 | `plane-bug-check` | Plane 查询、计数、汇总、评论、状态检查、复测证据核验 | Plane base/workspace/project/token/状态与字段配置 |
| 测试流程 | `plane-bug-retest-automation` | Plane 复测自动化、范围/账本校验、评论与激活门禁 | Plane 配置、仓库/分支映射、验证环境 |

公开仓库默认同步 6 个流程 skill；3 个平台/环境 skill 需显式 `--only` 同步。`plane-bug-check` 的 `scripts/plane_config.py` 等仓库内辅助文件会随安装保留；`neotest-tracking-gap-audit` 不内置任何公司内部追踪模块或日志脚本。

## 通用能力矩阵

| 能力 | 入口 | 输入 | 产出 |
|---|---|---|---|
| 环境体检与依赖安装 | `skills/mobile-ui-automation/scripts/doctor.sh`、`bootstrap-macos.sh`、`./install.sh` | macOS + 设备 | `[OK]/[ACTION]/[FAIL]` 报告；自动安装 Homebrew 依赖/Appium/drivers |
| 统一平台路由 | `skills/mobile-ui-automation/SKILL.md` | 平台、需求、UI、App 标识 | 路由到 Android/iOS skill，串起完整流程 |
| Android 真机 UI 操作 | `skills/android-real-device-testing/` + `scripts/adb_ui.py` | 包名、设备、操作目标 | UI dump、点击、输入、截图、toast 连拍、设备/版本信息 |
| iOS 真机 UI 操作 | `skills/ios-real-device-testing/` + `scripts/ios_ui.py`、`make-ios-caps.py` | UDID、Bundle ID、Team ID、caps | Appium 会话、元素查找/点击/输入、系统弹窗处理、截图/XML |
| 需求验收 | `docs/requirement-testing-workflow.md` + 平台/审计 skill | PRD、UI 原型、范围、账号角色 | 测试基线、覆盖表、问题清单（默认 9 列；需求验收三类模式 7 列）、可提 Bug 摘要 |
| 埋点审计 | `neotest-tracking-gap-audit` + 外部适配器 | 事件规格、远程源码、可选日志数据 | 事件/公参/私参/触发/去重/关联 ID 覆盖与缺陷 |
| Plane 查重与提单 | `plane-bug-check`、`feishu-bugs-to-plane` | Plane 本地配置、问题清单、负责人 | 查重结果、创建/复用回执、字段与通知活动核验 |
| 证据与报告模板 | `templates/` | 执行结果 | caps 模板、测试报告模板、问题清单模板 |
| 环境/排障知识库 | `docs/` + 平台 `references/` | 报错现象 | 前置步骤、16 条 iOS 踩坑、平台排障表 |

## Android vs iOS 能力差异

| 维度 | Android | iOS |
|---|---|---|
| 核心通道 | ADB（`adb_ui.py`）为主，Appium UiAutomator2 可选 | Appium XCUITest + WebDriverAgent（`ios_ui.py`） |
| 首次依赖 | USB 调试 + RSA 授权 + adb | macOS + Xcode + Apple ID/Team + WDA 签名 + 证书信任 |
| 会话模型 | 无长会话；每条 adb 命令即时执行 | 需先创建 Appium 会话，避免并发/频繁重建 |
| 系统弹窗 | 一般可通过 UI dump 或 Appium 处理 | ATT/权限/支付结果弹窗属 SpringBoard，用 `/alert/*` |
| 支付/内购 | Google Play 测试卡/测试订阅（如涉及） | StoreKit 沙盒面板需人工双击侧边键确认 |
| 常见环境行为 | WebView/Canvas 文本稀疏、非 ASCII 输入受限、厂商 ROM 差异 | 个人 Team 证书 7 天、Automation Mode、隧道 fallback、订阅刷新延迟 |
| 典型人工步骤 | 手机确认 USB 调试授权 | Xcode 登录、信任证书、管理员开启 Automation Mode、侧边键确认 |

## 典型工作流

1. **新电脑首次准备**：克隆仓库 → `./install.sh` → 按 `[ACTION]` 完成 Xcode/设备/管理员认证 → `doctor.sh` 达到 `READY`。
2. **单平台需求测试**：提供 PRD + UI 原型 + App 标识 + 环境/账号角色 → 对应平台 skill 读基线 → 核心冒烟并同步结论 → 全量覆盖 → 证据与报告。
3. **双平台需求测试**：Android 与 iOS 分别执行、分别输出覆盖表和问题清单；不把一个平台的结果外推到另一个平台。
4. **只做环境诊断**：运行 `doctor.sh` 或让 Codex 用 `$mobile-ui-automation` 检查，按 `[FAIL]`（缺工具/驱动）与 `[ACTION]`（人工步骤）逐项处理。
5. **代码审计或复测**：使用 `$audit-requirement-implementation`，按最新远程分支输出功能交互/埋点/多语言问题，再用 `$remaining-issues-report` 汇总。
6. **Plane 处理**：读取/汇总用 `$plane-bug-check`，复测自动化用 `$plane-bug-retest-automation`；创建、评论、激活、关闭等写操作均需当次明确授权。

## 外部依赖边界

- **Plane**：仅提供配置模板 `config/plane.env.example`。用户需在本机配置 base/workspace/project/issue prefix/状态/字段与 token 文件；token 不入库。
- **飞书/Figma/Lark**：文档与原型读取依赖用户本地已安装并授权的 skill/CLI/MCP；仓库不保存登录态、对象 ID 或内部链接。
- **埋点运行时查询**：`tracking_gap_audit.py` 通过 `TRACKING_AUDIT_MODULE` 与 `TRACKING_SLS_SCRIPT` 接外部适配器；未配置时明确失败，不猜测内部依赖。
- **测试账号与负责人**：每次由用户在当次对话提供；账号、验证码、人员姓名和负责人映射不写入通用 skill。

## 设计原则

- **能力与需求解耦**：不包含任何产品的默认包名、文案、账号、内部域名或负责人；所有示例使用占位符或运行时输入。
- **真实证据优先**：真机实测 > 测试环境/沙盒支付 > 静态源码线索；未验证的内容明确标注边界。
- **可恢复**：常见失败（会话冲突、隧道 fallback、锁屏、证书信任、Automation Mode 等）都有明确排查路径。
- **安全默认**：不保存凭据、不绕过系统安全限制、不产生真实扣费、不在未确认时操作外部工单；公开仓库同步先脱敏再阻断残留。
