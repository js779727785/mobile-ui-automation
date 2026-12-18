# 能力总览

本仓库把 Android / iOS 真机 UI 自动化与需求验收拆成可复用的 Codex skills、脚本、模板和文档。目标不是服务某一个具体需求，而是让任意新电脑克隆后，都能完成「环境准备 → 设备会话 → 按需求测试 → 证据与报告 → 可选提单」。

## 能力矩阵

| 能力 | 入口 | 输入 | 产出 |
|---|---|---|---|
| 环境体检与依赖安装 | `skills/mobile-ui-automation/scripts/doctor.sh`、`bootstrap-macos.sh`、`./install.sh` | macOS + 设备 | `[OK]/[ACTION]/[FAIL]` 报告；自动安装 Homebrew 依赖/Appium/drivers |
| 统一平台路由 | `skills/mobile-ui-automation/SKILL.md` | 平台、需求、UI、App 标识 | 路由到 Android/iOS skill，串起完整流程 |
| Android 真机 UI 操作 | `skills/android-real-device-testing/` + `scripts/adb_ui.py` | 包名、设备、操作目标 | UI dump、点击、输入、截图、toast 连拍、设备/版本信息 |
| iOS 真机 UI 操作 | `skills/ios-real-device-testing/` + `scripts/ios_ui.py`、`make-ios-caps.py` | UDID、Bundle ID、Team ID、caps | Appium 会话、元素查找/点击/输入、系统弹窗处理、截图/XML |
| 需求验收 | `docs/requirement-testing-workflow.md` + 两个平台 skill | PRD、UI 原型、范围、账号角色 | 测试基线、覆盖表、9 列问题清单、可提 Bug 摘要 |
| 证据与报告模板 | `templates/` | 执行结果 | caps 模板、测试报告模板、问题清单模板 |
| 环境/排障知识库 | `docs/` + 平台 `references/` | 报错现象 | 前置步骤、16 条 iOS 踩坑、平台排障表 |
| 相关扩展能力 | `docs/related-capabilities.md` | 外部工具/技能 | 飞书/Figma/工单/埋点等能力组合说明 |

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
5. **可选扩展**：需要飞书/Figma/工单/埋点审计时，在真实设备测试之外组合对应能力（见 `docs/related-capabilities.md`）。

## 设计原则

- **能力与需求解耦**：不包含任何产品的默认包名、文案、账号、内部域名或负责人；所有示例使用占位符。
- **真实证据优先**：真机实测 > 测试环境/沙盒支付 > 静态源码线索；未验证的内容明确标注边界。
- **可恢复**：常见失败（会话冲突、隧道 fallback、锁屏、证书信任、Automation Mode 等）都有明确排查路径。
- **安全默认**：不保存凭据、不绕过系统安全限制、不产生真实扣费、不在未确认时操作外部工单。

## 相关能力

除真机 UI 自动化外，还可在同一 Codex 工作流中组合需求文档读取、UI 原型读取、用例生成、静态需求审计、工单管理与埋点审计等能力，详见 [related-capabilities.md](related-capabilities.md)。
