# Repository Instructions for Codex

This repository packages reusable Android/iOS real-device UI automation skills, helper scripts, and documentation. It is intended to be generic and portable across machines and apps.

## Skill-First Routing

1. For environment setup, device readiness, or cross-platform routing, read `skills/mobile-ui-automation/SKILL.md` first.
2. For Android device testing, read `skills/android-real-device-testing/SKILL.md` and its `references/` as needed.
3. For iOS device testing, read `skills/ios-real-device-testing/SKILL.md` and `references/ios-appium-setup.md` as needed.
4. Prefer the scripts in the platform skill (`adb_ui.py`, `ios_ui.py`, `make-ios-caps.py`) over ad-hoc commands.

## Environment Preparation on a New Machine

- Start with `bash skills/mobile-ui-automation/scripts/doctor.sh` to see `[OK] / [ACTION] / [FAIL]`.
- Install/verify dependencies with `./install.sh`, `bash skills/mobile-ui-automation/scripts/bootstrap-macos.sh`, or `./scripts/install-skills.sh`.
- Do not overwrite existing Codex skills unless the user asks; `install-skills.sh` backs up on `--force` and skips existing skills by default.
- Steps requiring physical/user interaction (Xcode Apple ID login, Team ID ownership, iPhone trust/Developer Mode, macOS admin auth for Automation Mode, StoreKit side-button confirmation, Android RSA authorization) must be presented as explicit manual actions, never fabricated.

## Running Requirement Tests

- Default to the user's full provided scope, not just a few smoke checks. Run core smoke first, report its result, then complete the rest.
- Functional behavior follows the PRD text; visual style/interactions follow the UI prototype. Record conflicts instead of silently choosing.
- Capture evidence for key states (screenshots + UI XML/page source) in a dedicated evidence directory.
- Use the 9-column issue table by default: `# | 平台 | 优先级 | 问题/事件 | 复现步骤 | 当前现象 | 预期 | 影响 | 源码定位`; one root cause per row, sorted P0 → P3.
- Never create, edit, or close external tickets without explicit user confirmation in the current conversation. Never claim runtime verification from static source alone.

## Security and Sanitization

- Never commit or print account emails, passwords, verification codes, tokens, cookies, internal environment URLs, employee names, real Team IDs, or device UDIDs beyond local command use.
- Use placeholders such as `<APP_PACKAGE>`, `<BUNDLE_ID>`, `<UDID>`, `<TEAM_ID>`, `<WDA_BUNDLE_ID>` in docs and examples.
- Keep skills generic: do not add product-specific defaults, internal domains, bug-tracker project IDs, or private credentials.
- Test payments must stay in sandbox/test-card environments; never trigger real charges.

## Validation

Run `./scripts/validate-repo.sh` after changing skills, scripts, templates, or docs. It checks shell/Python syntax, JSON files, skill frontmatter, and scans for sensitive/product-specific strings.
