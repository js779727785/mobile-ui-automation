---
name: android-real-device-testing
description: Android 真机 UI 自动化与需求验收。用户已连接 Android 真机或模拟器，并提供 PRD、Figma/HTML/图片原型或测试用例，要求做真机冒烟、完整测试、回归、证据采集与问题清单时使用。适用于任意 App，不绑定具体产品或商业化功能；不用于纯静态源码审计。
metadata:
  short-description: Android 真机 UI 自动化、需求验收与证据采集
---

# Android 真机测试

## 适用与输入

用户明确要求「Android 真机测试 / 按需求验证 Android 实现 / 连上真机发需求和 UI 地址」时使用。默认范围是用户给出的全部需求与 UI 原型，而不是只跑几个冒烟点。

显式触发：`用 $android-real-device-testing 跑 Android 真机测试`，或直接说「Android 真机已连，按这份 PRD 和 UI 地址完整测试」。

开测前按需收集（缺失且影响执行时再问）：

- 设备：`adb devices` 确认真机或模拟器；`adb_ui.py info` 记录型号、Android 版本、分辨率和包版本。
- App：包名 `<APP_PACKAGE>`（可从 `adb shell pm list packages` 或用户提供信息获取）。
- 需求与 UI：PRD 文档/链接/文件；Figma、HTML 或图片原型。
- 环境与账号：测试环境、账号角色（如新用户/老用户/已订阅/未订阅）、登录方式（邮箱验证码、密码、第三方等）；账号和验证码只用于当次操作，不写入报告、记忆或仓库。
- 范围与跳过项：冒烟/全量/指定模块/回归；用户确认的跳过项与已知问题。

环境未准备好时，优先使用仓库内的 `mobile-ui-automation` 环境检查/安装脚本（见 `docs/macos-prerequisites.md` 或 `skills/mobile-ui-automation/scripts/`）。

授权边界：默认只读测试并采集证据；不改仓库、不创建或关闭外部工单，除非用户明确要求；不产生真实扣费。

## 0. 启动前置检查与缺失项提示（强制）

开始任何设备操作前，先运行 `mobile-ui-automation` 的 `scripts/doctor.sh` 或 `python3 scripts/adb_ui.py devices`，并先输出一个“前置检查”清单：已满足项标 ✅；缺失项标 ❌，并写明“为什么阻塞 + 用户需要执行的具体操作 + 一次性/每次开测前”；建议项标 ⚠️。任何启动错误都必须映射到具体前置项后再报错，不能只输出泛化失败。

常见错误映射：

- `adb devices` 无设备或状态为 `unauthorized` → 提示用户打开 USB 调试，并在手机上确认「允许 USB 调试」。
- `adb_ui.py devices` 失败 → 检查 `adb` 是否安装、USB 线是否支持数据传输、设备是否解锁。
- 未找到 App 或包名 → 提示用户安装对应测试包，或提供正确包名。
- 缺少账号、环境、PRD 或 UI 地址 → 直接向用户索要，不猜测；账号与验证码不写入报告、记忆或仓库。

## 1. 验收基线

1. 读全部 PRD，抽取：入口、页面、字段、文案、按钮、状态、可见条件、交互、错误/取消/重试/回退、数据口径，以及范围内的埋点与多语言要求。
2. 读全部 UI 原型，抽取：字段、文案、排序、状态、点击目标与跳转。
3. 规则：功能逻辑以 PRD 文案为准，展示样式与交互以 UI 原型为准；两者冲突时记录为差异，不静默取其一。
4. 按 PRD 分组建验收清单；先跑核心冒烟，再完整覆盖。

## 2. 真机执行

优先使用 `scripts/adb_ui.py`（或等价 adb 命令）。操作前先 dump 定位，不盲点坐标。

```bash
python3 scripts/adb_ui.py devices
python3 scripts/adb_ui.py info --pkg <APP_PACKAGE>
python3 scripts/adb_ui.py dump --out /tmp/android-run/01_home.xml
python3 scripts/adb_ui.py texts
python3 scripts/adb_ui.py find "下一步" --exact
python3 scripts/adb_ui.py tap-text "下一步"
python3 scripts/adb_ui.py shot /tmp/android-run/01_home.png
python3 scripts/adb_ui.py type "user@example.com"
python3 scripts/adb_ui.py key back
python3 scripts/adb_ui.py swipe 540 1800 540 600 --duration 300
python3 scripts/adb_ui.py toast-tap 540 2000 /tmp/android-run/toast
```

执行要点：

- 关键状态同时保留截图和 UI XML：`shot` + `dump --out`，放独立证据目录（如 `/tmp/android-test-YYYYMMDD/`），文件名包含页面、动作、状态。
- 登录/切换账号：按用户指定方式执行；输入验证码/密码后不要回显或写入报告。
- 核心冒烟：登录 → 主入口 → 核心流程/支付/广告/兑换等关键路径 → 状态刷新 → 到账/权益/记录 → 账号切换。冒烟跑完先同步一次结论。
- 阻塞处理：遇到阻塞记录原因与证据，不停止；继续把其余可执行项完整测完，未覆盖项按原因分类。
- 异常分支：取消、返回、重复进入、冷启动、切后台、弱网/断网、权限拒绝、余额不足、账号状态不符等；能测则测，不能测标为阻塞/未覆盖。
- 支付/广告（如涉及）：仅用测试卡/沙盒/测试配置；按「拉起收银台 → 支付成功 → App 状态刷新 → 到账 → 交付 → 流水」逐段验证；环境无填充、测试价与 PRD 示例价不同等先标「环境行为/待确认」，除非有独立证据证明客户端错误。
- 辅助定位：`adb logcat -c` → 复现 → `adb logcat -d --pid=$(adb shell pidof <APP_PACKAGE>)`；日志只作辅助证据，不输出敏感信息。
- 证据层级：真机实测 > 测试支付/测试环境 > 静态源码线索。本地仓库可能落后远端，引用源码时注明仅线索，不代表部署版本。
- 若页面是 WebView/Flutter/Canvas/自定义绘制导致 XML 文本稀疏，改用截图 + 页面坐标、可访问性节点或 Appium XCUITest/UiAutomator2 定位，并在结果里注明定位限制。

## 3. 结果与问题清单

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
4. **可提 Bug 摘要**：拟提清单（标题、优先级、根因、是否已被现有工单覆盖、建议负责人）。
5. 如用户明确要求提单：先做现有工单查重、确认各端负责人，再创建并回读核验；功能交互每个独立根因单独一张，埋点和多语言每个需求每个有问题的端各汇总一张；旧单确认被对应端汇总单覆盖并回读后再关闭，不重复建单；未获得确认前不创建、不修改、不关闭工单。

## 4. 常见故障速查

| 现象 | 常见原因 | 处理 |
|---|---|---|
| `adb devices` 为空或 `unauthorized` | 未开 USB 调试、未授权 RSA、线缆/驱动问题 | 解锁手机重新插线并允许 USB 调试；`adb kill-server && adb devices` |
| 多个设备导致命令失败 | 同时连接多台设备 | 所有 `adb_ui.py` 命令加 `--serial <SERIAL>` |
| `uiautomator dump failed` | 锁屏、页面持续动画、系统繁忙 | 解锁并保持亮屏；等待页面稳定重试；必要时截图后走坐标/Appium |
| `find` 找不到文本 | WebView/Canvas/Flutter 或文本在 content-desc | 查看 `dump` 原始 XML 的 content-desc；改用截图+坐标或 Appium 元素定位 |
| `input text` 中文/特殊字符失败 | `adb shell input text` 仅可靠支持 ASCII | 使用 ASCII 测试数据、剪贴板/输入法方案，或改用 Appium 输入 |
| 操作后 App 状态不对 | 之前步骤残留或弹窗遮挡 | 先 `dump` 看当前界面和弹窗；按需 force-stop/重启 App 后重试 |
| 支付/广告流程异常 | 沙盒账号、测试卡、广告无填充或地区差异 | 记录为环境行为/阻塞；先确认测试配置与沙盒状态，再判断是否客户端缺陷 |

更完整的 Android 连接、Appium UiAutomator2、权限、日志与排障见 `references/android-appium-setup.md`。

## 参考

- `references/android-appium-setup.md`：Android 真机前置条件、ADB/Appium 搭建、常见故障与检查清单。
- 脚本：`python3 scripts/adb_ui.py --help`。
- 通用需求测试流程与报告模板：仓库 `docs/requirement-testing-workflow.md`、`templates/`。
