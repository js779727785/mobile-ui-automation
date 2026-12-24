# 快速开始与 Codex 用法

## 1. 前置条件

- 一台 Mac（iOS 真机自动化必须；Android ADB 在 macOS/Linux 均可手动使用）。
- 目标设备：Android 真机（或模拟器）/ iPhone 真机；数据线可传数据。
- iOS：Xcode（App Store 安装并至少启动一次）、Apple ID（用于签名 WDA；免费 Personal Team 可用）。
- 网络：可访问 Homebrew/npm/GitHub（用于安装依赖与克隆仓库）。
- Codex：本机已安装 Codex CLI/桌面端；skills 默认安装到 `${CODEX_HOME:-~/.codex}/skills`。

完整手工步骤见 [macos-prerequisites.md](macos-prerequisites.md)。

## 2. 克隆与一键安装

```bash
git clone git@github.com:js779727785/mobile-ui-automation.git
cd mobile-ui-automation
./install.sh
```

`./install.sh` 会：

1. 运行 `bootstrap-macos.sh`：检查/安装 Homebrew 的 `node`、`android-platform-tools`，npm 全局 `appium`，以及 Appium drivers `uiautomator2`、`xcuitest`；
2. 运行 `scripts/install-skills.sh`：把 `skills/` 下的 9 个 skill（3 个平台/环境技能 + 6 个测试流程技能）安装到 Codex skills 目录（默认跳过已存在的同名 skill，避免覆盖本地定制）；
3. 运行 `doctor.sh`：输出环境状态与仍需人工完成的 `[ACTION]`。

常用选项：

```bash
./install.sh --check                # 只检查，不安装
./install.sh --skills-only          # 只安装 skills
./install.sh --bootstrap-only       # 只检查/安装依赖
./install.sh --dry-run              # 打印将执行的命令，不实际执行
./install.sh --ios-only             # 只处理 iOS
./install.sh --android-only         # 只处理 Android
./install.sh --skills-only --link   # 软链接安装 skills，git pull 后自动更新
./install.sh --skills-only --force  # 备份并替换已有同名 skills
```

### 安装 skills 的细节

直接调用：

```bash
./scripts/install-skills.sh                 # 复制安装到 ~/.codex/skills
./scripts/install-skills.sh --link          # 软链接安装
./scripts/install-skills.sh --force         # 备份后替换已有 skill
./scripts/install-skills.sh --dest /tmp/test-skills  # 指定目录
```

已有同名 skill 默认跳过，并在 `--force` 时先备份到 `<dest>/.backup/<skill>-<timestamp>`。安装完成后请新开一个 Codex 对话，让 skills 被发现。

### 从本机 Codex skills 同步回仓库

如果在本机 Codex 更新了 skill，使用同步器把脱敏后的版本写回本仓库：

```bash
./scripts/sync-codex-skills.sh --dry-run
./scripts/sync-codex-skills.sh --stage /tmp/skill-sync-review
./scripts/sync-codex-skills.sh --apply
./scripts/sync-codex-skills.sh --apply --force
./scripts/sync-codex-skills.sh --apply --force --only android-real-device-testing
```

- 默认同步 6 个流程 skill：`remaining-issues-report`、`feishu-bugs-to-plane`、`audit-requirement-implementation`、`neotest-tracking-gap-audit`、`plane-bug-check`、`plane-bug-retest-automation`。
- 3 个平台/环境 skill（`mobile-ui-automation`、`android-real-device-testing`、`ios-real-device-testing`）需显式 `--only` 同步。
- 同步器会移除邮箱、本机路径、日期、非公开 URL、UUID、飞书 ID、工单号、验证码和私有 denylist 词；硬密钥或脱敏残留会直接阻断写入。
- 已有仓库文件与脱敏源不一致时，`--apply` 默认拒绝覆盖。先 `--stage` 到仓库外目录，人工对比并合并差异，再决定是否使用 `--apply --force`；不要用内部默认值覆盖仓库中已泛化的脚本实现。
- 私有 denylist 默认位于 `${CODEX_HOME:-~/.codex}/private/skill-sync-denylist.txt`，仅本机使用，不提交、不打印内容。
- `--apply`/`--apply --force` 写入后会自动执行 `./scripts/validate-repo.sh`。同步后人工复核 diff，确认能力、流程和安全闸门未减少。

## 3. 完成一次性人工步骤

`doctor.sh` 中的 `[ACTION]` 是不能也不应该由脚本伪造的步骤：

### Android

- 手机开启开发者选项 → USB 调试；
- 连接 USB，手机上允许 RSA 调试授权；
- `adb devices` 显示 `<SERIAL> device`。

### iOS

- Xcode → Settings（⌘,）→ Accounts 登录 Apple ID；
- 确认该账号拥有的 Team ID（`security find-identity -v -p codesigning` 可辅助查看带 Team ID 的签名身份）；
- iPhone 连接后解锁并「信任此电脑」，开启开发者模式；
- 若 `/usr/bin/automationmodetool` 提示需要认证，在终端执行：

```bash
sudo /usr/bin/automationmodetool enable-automationmode-without-authentication
```

- 第一次 WDA 安装后，在 iPhone「设置 → 通用 → VPN 与设备管理」信任开发者证书；
- 自动锁定设为「永不」，测试时保持解锁；
- 涉及沙盒购买时，App Store 登录沙盒账号，并准备在手机上双击侧边键确认。

## 4. 验证环境

```bash
bash skills/mobile-ui-automation/scripts/doctor.sh
```

期望末尾为 `STATUS: READY`。如果仍有 `[FAIL]`，按提示修复；`[ACTION]` 表示需人工确认设备/账号/信任等。

## 5. 第一次运行

### Android

```bash
python3 skills/android-real-device-testing/scripts/adb_ui.py devices
python3 skills/android-real-device-testing/scripts/adb_ui.py info --pkg com.example.app
python3 skills/android-real-device-testing/scripts/adb_ui.py dump --out /tmp/android-run/home.xml
python3 skills/android-real-device-testing/scripts/adb_ui.py shot /tmp/android-run/home.png
```

### iOS

```bash
# 终端 1：启动 Appium
appium --port 4723 --log-level info

# 生成 caps（把占位符替换成真实值）
python3 skills/ios-real-device-testing/scripts/make-ios-caps.py \
  --udid <UDID> \
  --bundle-id <BUNDLE_ID> \
  --team-id <TEAM_ID> \
  --wda-bundle-id <WDA_BUNDLE_ID> \
  --out /tmp/ios_caps.json

# 终端 2：创建会话并操作
python3 skills/ios-real-device-testing/scripts/ios_ui.py session --caps /tmp/ios_caps.json
python3 skills/ios-real-device-testing/scripts/ios_ui.py texts
python3 skills/ios-real-device-testing/scripts/ios_ui.py shot /tmp/ios-run/home.png
python3 skills/ios-real-device-testing/scripts/ios_ui.py delete-session
```

如果创建会话报错，按 [ios-startup-pitfalls.md](ios-startup-pitfalls.md) 或 `skills/ios-real-device-testing/references/ios-appium-setup.md` 排查后再重试。

## 6. 在 Codex 中调用

示例提示词：

```text
用 $mobile-ui-automation 检查本机 Android 和 iOS 真机自动化环境，缺的前置依赖帮我装好，
需要我手动完成的列出来。
```

```text
用 $android-real-device-testing 按下面需求在 Android 真机上测试，先跑核心冒烟并同步结论，
再完整测试，最后输出测试基线、分 PRD 覆盖表、问题清单（默认 9 列；需求验收三类模式 7 列）和可提 Bug 摘要。
PRD: <链接/文件>
UI: <Figma/HTML/图片>
App 包名: <APP_PACKAGE>
环境与账号角色: <env> / <角色>（账号登录方式按当次提供）
跳过项: <无/已知问题>
```

```text
用 $ios-real-device-testing 按下面需求在 iPhone 真机上测试，其他要求同上。
Bundle ID: <BUNDLE_ID>
```

按需求测试的通用规则与输出格式见 [requirement-testing-workflow.md](requirement-testing-workflow.md)。

## 7. 运行时配置与外部依赖

skills 不保存账号、验证码、token、内部地址或负责人。缺少输入时会在当次对话询问；非敏感 Plane 配置可放在本地 `config.env`，token 单独存放：

```bash
mkdir -p "${CODEX_HOME:-$HOME/.codex}/plane"
cp config/plane.env.example "${CODEX_HOME:-$HOME/.codex}/plane/config.env"
chmod 600 "${CODEX_HOME:-$HOME/.codex}/plane/config.env"
```

详见 [runtime-inputs.md](runtime-inputs.md)。埋点的运行时日志核验需要用户提供外部追踪适配器和日志查询脚本，仓库不内置任何公司内部依赖。

## 8. 更新与维护

```bash
git pull
./scripts/install-skills.sh --force   # 复制模式需要重新安装
# 或最初使用 --link，则 git pull 后直接生效
```

修改仓库内容后运行 `./scripts/validate-repo.sh` 做语法、JSON、skill frontmatter 与脱敏自检。
