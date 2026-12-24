# Repository Instructions for Codex

This repository packages reusable Android/iOS real-device UI automation skills, workflow skills for requirement audits/tracking/Plane, helper scripts, and documentation. It is intended to be generic and portable across machines and apps.

## Skill-First Routing

1. For environment setup, device readiness, or cross-platform routing, read `skills/mobile-ui-automation/SKILL.md` first.
2. For Android device testing, read `skills/android-real-device-testing/SKILL.md` and its `references/` as needed.
3. For iOS device testing, read `skills/ios-real-device-testing/SKILL.md` and `references/ios-appium-setup.md` as needed.
4. For requirement implementation audits/retests, read `skills/audit-requirement-implementation/SKILL.md` first.
5. For analytics tracking audits or runtime log checks, read `skills/neotest-tracking-gap-audit/SKILL.md` first.
6. For remaining-issue/final-issue output, read `skills/remaining-issues-report/SKILL.md` first.
7. For Feishu issue documents converted to Plane bugs, read `skills/feishu-bugs-to-plane/SKILL.md` first.
8. For Plane queries, summaries, retests, comments, states, or automation, read `skills/plane-bug-check/SKILL.md` and `skills/plane-bug-retest-automation/SKILL.md` as applicable.
9. Prefer the scripts in the relevant skill (`adb_ui.py`, `ios_ui.py`, `make-ios-caps.py`, `plane.sh`, `filing.py`, `tracking_gap_audit.py`) over ad-hoc commands.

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

- This repository is public. Never commit or print account emails, passwords, verification codes, tokens, cookies, internal environment URLs, employee names, customer/company identifiers, real Team IDs, device UDIDs, internal issue keys, Feishu/Figma object IDs, or local user paths beyond local command use.
- Use placeholders such as `<APP_PACKAGE>`, `<BUNDLE_ID>`, `<UDID>`, `<TEAM_ID>`, `<WDA_BUNDLE_ID>` in docs and examples.
- Keep skills generic: do not add product-specific defaults, internal domains, bug-tracker project IDs, or private credentials.
- Test payments must stay in sandbox/test-card environments; never trigger real charges.
- When a concrete account, project, branch, channel, adapter, or owner is required at runtime, ask the user in the current conversation; do not bake it into a skill.

## Skill Sync and Capability Preservation

- Sync from local Codex skills with `./scripts/sync-codex-skills.sh --dry-run` and `--stage /tmp/skill-sync-review` first. `--apply` refuses to overwrite existing repository files that differ from the sanitized source; use `--apply --force` only after manually reviewing and preserving generic implementations.
- Default sync covers the 6 workflow skills: `remaining-issues-report`, `feishu-bugs-to-plane`, `audit-requirement-implementation`, `neotest-tracking-gap-audit`, `plane-bug-check`, `plane-bug-retest-automation`.
- The 3 platform skills (`mobile-ui-automation`, `android-real-device-testing`, `ios-real-device-testing`) require explicit `--only <name>` so machine-specific platform customizations are not silently overwritten.
- The private denylist (`${CODEX_HOME:-~/.codex}/private/skill-sync-denylist.txt` or `--denylist`) is local-only. Never copy its contents into this repository, logs, commits, or responses.
- Sanitization must replace only concrete sensitive values with placeholders or runtime prompts. Do not remove commands, evidence requirements, output contracts, review gates, or safety checks from a skill.
- The sync helper blocks hard secrets and blocks files when sensitive markers remain after sanitization. It skips binary/private-looking files and preserves repository-only helper files not present in the source skill.
- Do not blindly force-overwrite genericized implementations such as `tracking_gap_audit.py`; some source skills depend on private local adapters while the repository versions use public runtime configuration.
- Runtime dependencies such as Plane API access, Feishu/Figma readers, and external tracking/SLS adapters must be configured locally by the user; never embed internal endpoints, install paths, or credentials.

## Validation

Run `./scripts/validate-repo.sh` after changing skills, scripts, templates, or docs. It checks shell/Python syntax, JSON files, skill frontmatter, credentials/private URLs/IDs/emails/local paths, and sensitive or generated artifacts that would be committed. CI runs the same validator without any private denylist, so public checks must pass without it.
