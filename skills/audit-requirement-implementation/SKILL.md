---
name: audit-requirement-implementation
description: Audit whether one or more repositories implement a requirement described in Feishu/Lark docs, UI images, Figma prototypes, tickets, or other specs. Use for 需求测试、需求验收、需求复测、功能是否符合需求、埋点/多语言/UI 交互联合校验, and server/Android/iOS/H5 audits. Retest only the latest remote source code without builds, automated test execution, runtime calls, or devices; report by platform and by functionality/interaction, analytics, and localization; ask for confirmation and assignees before creating Plane bugs.
---

# Requirement Implementation Audit

Perform a read-only, acceptance-style audit. Plane filing is a separate, user-authorized follow-up after the findings are presented. Treat the requirement source as the baseline and remote Git refs as code truth.


## 运行时输入（缺失先询问用户）

执行前先检查本次所需参数；缺少且会影响结果时，一次性向用户询问，不自行猜测或沿用旧值：

- 目标产品/项目、测试环境 URL、App 包名或 Bundle ID、设备序列号/UDID；
- PRD、UI 原型或测试用例来源，测试范围与跳过项；
- 登录方式、测试账号与验证码/密码（只在当次对话使用，不写入仓库、报告或记忆）；
- Plane 的 base URL、workspace、project ID、issue prefix、token/token 文件、当前用户邮箱、状态名、负责人及自定义字段；
- 仓库清单与分支映射（用户指定优先；未指定时先确认 test/dev/prod 分支）。

非敏感本地配置可放在 `${CODEX_HOME:-~/.codex}/plane/config.env`（`chmod 600`）；token 只放在 `${CODEX_HOME:-~/.codex}/plane/token` 或当次环境变量。仓库只保留 `.example` 模板。

## Requirement-Acceptance Three-Category Output

When the user asks for requirement tests/acceptance/retests by requirement, especially with「每个需求 3 类 Bug」or the seven-column format, this contract overrides the default nine-column platform × dimension output in Step 5:

1. Group findings by requirement, then inside each requirement use three fixed categories: `功能交互`, `埋点`, `多语言`.
2. Use exactly these seven columns for every non-empty category table (no `#` or priority column):

   `验收项 | 平台 | 前置条件 | 步骤 | 问题现象 | 预期 | 证据`

3. In `功能交互`, keep one independent root cause per row; file one Plane Bug per root cause. Ten independent problems on one platform produce ten bugs.
4. In `埋点`, split by requirement × platform. For each platform with findings, create one table and one Plane Bug; keep Android, iOS, and H5 separate and never merge summaries across platforms. Multiple analytics issues on the same requirement + platform still produce one summary bug; skip platforms with no findings.
5. In `多语言`, split by requirement × platform in the same way; create one table and one Plane Bug per affected platform, never merged across platforms or with 埋点. Multiple localization issues on the same requirement + platform produce one summary bug.
6. Plane Bug titles include `【需求简称】`; real-device bugs also include `真机测试`. Functional titles state the root cause; aggregated titles use `埋点问题汇总` / `多语言问题汇总` and identify the single platform. Descriptions keep the same seven-column table, evidence links, and real-device screenshots.
7. Before creating, deduplicate against existing Plane tickets. When authorized to align existing tickets, close or merge split analytics/localization tickets only after re-reading them and confirming the corresponding per-platform summary ticket covers every original item for that platform.
8. Do not mix runtime and static evidence: rows without runtime verification state the static boundary; real-device rows must include screenshot/evidence references.

## Default Requirement-Test Scope

When the user says 需求测试、需求验收、需求复测、是否符合需求, or gives a PRD/UI image and asks to test it, run the full acceptance scope by default. Do not reduce the task to code existence or analytics alone.

Always audit all four lanes:

1. **Functionality**: server rules, API/contract, persistence, state transitions, client behavior, failure/retry/cancel/re-entry paths.
2. **Analytics**: event names, public/private params, enums, trigger timing, deduplication, correlation IDs, mapper/downstream delivery.
3. **Localization**: every required key in every supported locale, exact copy, placeholders, pluralization, truncation, fallback, and mixed-language risk.
4. **UI contract**: visible fields, copy, ordering, capitalization, visibility conditions, disabled/loading/error states, navigation, tap targets, and the trigger attached to each interaction.

Also include every in-scope repository/platform. For a normal product requirement, default to `服务端 + Android + iOS`, plus `H5` when the requirement includes web/H5 pages; exclude a platform only when the requirement or user explicitly excludes it, and state that exclusion.

Treat the latest remote branch and the UI image/prototype as equal acceptance sources. If the formal text, comments, whiteboard, and UI image conflict, record the conflict; do not silently pick one.

## Select Branches

Apply branch rules in this order:

1. Use an explicitly requested branch when the user supplies one.
2. For an online, production, live, or release audit, use the applicable server modules and Android/iOS repositories at remote `origin/master`.
3. For a test-environment audit, use every configured server repository/module at its latest remote `origin/test`, and use Android and iOS at `origin/dev`. Map each requirement to its responsible repository or module, and state any explicitly excluded repository/platform.

Fetch and inspect every selected remote-tracking ref, never an unrefreshed local branch. Record the exact SHA for each repository. If a repository or branch is unavailable, report that gap instead of substituting another branch. Do not equate `origin/master` code with proof that the same SHA is deployed in production.

## Build the Acceptance Baseline

1. Match and use the relevant source skill before generic browsing. Use the Lark/Feishu document skills for Feishu content and the Figma skills when a prototype is part of the request.
2. Read the main document and every embedded sheet, attachment, image, linked section, whiteboard, or prototype node needed to understand acceptance behavior.
3. Extract a compact matrix of:
   - protocol fields, types, enums, and required parameters;
   - configuration and administration behavior;
   - server payload and API requirements;
   - client parsing, navigation, compatibility, fallback, analytics, localization, and documentation requirements;
   - UI elements, visibility conditions, ordering, copy, disabled/loading/error states, tap actions, and trigger timing;
   - explicit acceptance criteria and error cases.
4. For each UI image, extract a field-level contract: `element | state | visibility condition | label/key | expected locale copy | interaction | trigger | navigation/result`. Include fields embedded in comments/annotations when they affect behavior.
5. For every requirement or UI field that carries copy, an analytics event, or private parameters, resolve the applicable coupling: `field -> localization key/locales -> event -> private params -> trigger -> expected value`. Do not audit localization and tracking as unrelated afterthoughts.
6. Record contradictions in the requirement source. Use the clearest formal acceptance criterion for the audit, but report the conflict separately instead of silently choosing one interpretation.

### Field-Driven Localization and Tracking Coupling

For each requirement/UI field that is user-visible or drives an action:

1. If the requirement references a localization key or language table, verify the actual render path uses that key and inspect every listed locale, including placeholders, plural forms, truncation, and fallback. Key existence alone is not compliance.
2. If the requirement or UI field defines, names, or directly implies an analytics event/private parameter, verify the same field interaction/trigger through the final payload: key, type, enum, conditional presence, value source, deduplication, and correlation ID.
3. Treat hardcoded copy, another field's key, a progress/dynamic string that replaces the prescribed description, or a private parameter populated from an unrelated source as a localization/tracking defect, not a cosmetic detail.
4. When tracking is marked `待补充` / `待定义` and the user did not explicitly ask to fill or test that later specification, mark it `not_applicable` with reason `pending_definition / out_of_scope`; do not invent event names or private parameters and do not count them as defects.
5. A field with no localization or tracking obligation in the source must be marked `not_applicable` with the reason; this is not an omission.

## Acceptance Coverage Gate

Before tracing implementation, build a requirement coverage ledger. Each row is one independently testable requirement and must include:

`R-ID | source | platform | lane | entry/trigger | expected behavior | UI/localization obligations (key + locales) | state/order constraints | analytics/contract obligations (event + private params) | scenario | code path | evidence | conclusion | issue ID`

`lane` is one of `functionality`, `analytics`, `localization`, `ui`, `contract`, `compatibility`, or `data`. A single user-visible flow normally creates multiple ledger rows, one per applicable lane.

Allowed conclusions: `compliant`, `defect`, `partial`, `pending_acceptance`, `not_observed`, `insufficient_evidence`, `not_applicable`, `conflict`. `not_applicable` requires a reason. `defect` and `partial` require an issue ID. The ledger counts must reconcile before reporting completion; run `python3 ../neotest-tracking-gap-audit/scripts/audit_ledger_check.py --ledger <path>` when the ledger is JSON.

### Multi-pass discovery gate

For full/retest audits, do not stop after the first pass that only proves code/event existence. Record `pass_1`, `adversarial_pass`, and `final_reconcile`, plus `discovery` counts (`initial_issue_count`, `final_issue_count`, `added_root_causes`, `merged_count`, `removed_count`, `excluded_candidates`). The first-pass count may legitimately be lower than the final count, but the difference must be explained. After `final_reconcile`, run the ledger checker above; a failed ledger prohibits a “complete / fixed / no issue” conclusion, Plane write-back, or issue activation. Do not repeat a successful check unless the ledger changes.

Use the dimension matrix in `../neotest-tracking-gap-audit/references/requirement-test-matrix.md` and the hardening rules in `../neotest-tracking-gap-audit/references/audit-hardening.md` when the requirement touches analytics, payment, order, identity, exposure, attribution, recovery, or cross-entry context.

Apply these scenario dimensions where relevant:

- happy path and first visible/loaded state;
- failure, fallback, degraded mode, empty response, missing configuration, and invalid data;
- cancel, close, back, interrupted operation, and permission denial;
- duplicate entry, page re-entry, cache hit, stale context, and reused identifiers;
- retry, resume, recovery, compensation, callback, replay, and automatic continuation;
- async data arriving after first frame, late data, and no data;
- cold start, warm start, foreground/background transition, and process death;
- guest, login, logout, account switch, auth failure, and expired token;
- every entry point, deep link, Push route, and external jump;
- every payment channel, platform, and client/server compatibility path.

For each requirement also inspect:

- all runtime emitters/call sites and every early `guard`/`return` that can skip the behavior;
- state transitions and ordering constraints, not only final fields;
- whether user-initiated actions can be confused with automatic/system actions;
- ID lifecycle: creation, persistence, reuse, reset, propagation, mapper handling, and downstream deduplication;
- final serialized payload, API request/response, UI state, and analytics facts;
- semantic correctness of similarly named fields, such as payment channel versus payment method, action type, login/exit/order state, and failure versus unknown;
- enum consistency across pages, channels, and Android/iOS; a contract-valid value in one enum does not excuse a second contradictory enum elsewhere;
- confirmed failure, cancellation, timeout, and unknown result as separate branches with their own reason/evidence;
- context propagation from entry to detail/load/play/purchase/result, including source and original exposure/session IDs;
- cross-repository ownership: client state, server contract, mapper, and downstream storage;
- regression of the previous issue list, with every old item marked `fixed / still_exists / partial / insufficient_evidence`.

An analytics event existing, a field being present in a struct, or one happy-path call site is not evidence that the requirement is implemented. High-risk areas (payment, recharge, order, login/identity, attribution, result/revival, deduplication, automatic continuation) require a second adversarial pass over failure, re-entry, retry, and cross-entry paths.

The adversarial pass must explicitly answer:

1. Are there other call sites, wrappers, deep links, Push routes, login returns, or recharge returns?
2. Which `guard`, `return`, `if`, or early-exit branch skips the behavior?
3. What happens on failure, cancel, back, close, retry, resume, compensation, callback, cache, background/foreground, or process death?
4. Where is each ID created, persisted, reused, reset, propagated, and finally serialized?
5. Does the final payload/API/UI state preserve the requirement, or only an intermediate model?
6. Does the same root cause reproduce on the other platform, entry point, payment channel, or configuration?

Reject false-positive candidates explicitly and retain the rejection reason in `meta.discovery.excluded_candidates`; do not silently carry an old false report into the next round.

If any ledger row or scenario dimension is unverified, state it explicitly; do not silently collapse it into a pass.

## Coverage-Preserving Execution Efficiency

- After the requirement baseline is complete, keep a run manifest with the document revision, selected repositories/refs, refreshed SHAs, and ledger path. Refresh each distinct repository/ref once per run and read that repository's worktree status and instructions once. Use the recorded SHA throughout this run. A new run, changed requirement revision, changed branch target, or changed environment requires a fresh snapshot.
- Fetch independent repositories with bounded concurrency, up to four repositories at a time. Do not run simultaneous Git operations against the same repository. After snapshots are ready, independent repository-level source tracing may run concurrently. Do the cross-repository contract and state-flow reconciliation after those traces finish.
- Batch ledger rows by repository, event/API, and shared implementation path. Inspect shared source evidence once and reference it from every applicable row, while independently checking each row's acceptance criteria, scenario coverage, final payload, and platform applicability. Shared evidence never merges distinct root causes or skips a row.
- Start with exact requirement fields and known call sites, then widen searches to aliases, wrappers, nearby terms, and alternate entry points wherever the ledger or adversarial checks require it. Stop expanding a path only after every applicable ledger row has complete evidence.
- Build report tables directly from the finalized ledger. Run the final ledger checker once after `final_reconcile` and immediately before reporting or writing. If any ledger content changes afterward, run it again. Preserve `pass_1`, `adversarial_pass`, and `final_reconcile` in every full audit.

## 4. Pull Remote Latest Code and Retest Statically

This workflow is source-only. Inspect test files as supporting code evidence, but never run build, test, app-launch, API-runtime, SLS, simulator, emulator, or device commands. This remains true when a test target or runnable suite exists. Record runtime-only acceptance as `待验收` and continue the static audit.

For every repository in scope:

1. Read its `AGENTS.md`, `CLAUDE.md`, or equivalent repository instructions.
2. Check worktree status without modifying it.
3. Fetch the selected branch from `origin`, resolve the refreshed remote SHA, and report a concrete failure if the fetch or ref resolution fails.
4. Preserve all user changes. Do not checkout, reset, clean, merge, rebase, or create a worktree unless the user explicitly requests or permits it.
5. When the local branch differs from the selected remote ref, inspect with `git grep <pattern> <remote-ref>`, `git show <remote-ref>:<path>`, `git diff`, and `git log`. Do not audit stale working-tree files.

### Trace the Implementation End to End

Search exact requirement fields first, including naming variants such as camelCase and snake_case. Then search aliases, legacy protocols, nearby domain terms, ownership modules, tests, and docs.

Trace all applicable links:

```text
admin/config -> request DTO -> validation -> persistence -> payload/API
payload -> client model/parser -> target mapper -> navigation -> page
invalid data -> fallback/error UI -> analytics/reporting
UI image -> visibility/state branch -> string key -> all locale files -> rendered copy/layout
contract -> compatibility documentation -> tests
```

Use these judgment rules:

- Existing pages or deeplink routes do not prove that a new payload protocol is integrated.
- A field found only in docs, tests, migrations, or dead code is not an implemented runtime path.
- A repository with no matching code is not automatically defective; first determine whether another repository owns that responsibility.
- Verify cold start, warm start, foreground presentation, and background notification paths when the requirement affects Push or deep links.
- Check every enum target and every target-specific required parameter, not only one happy path.
- Check backward compatibility and malformed, missing, unknown, unauthorized, and unavailable-page behavior.
- For every UI field, check whether the code uses the correct condition, copy key, ordering, state, and interaction trigger rather than merely rendering the field somewhere.
- For each localization key, verify that the actual render path uses it, then search all locale files and verify placeholder count/types, plural forms, truncation, and fallback behavior.
- For each requirement/UI field with an analytics obligation, trace its event and private parameters at the same trigger to the final payload; verify key, type, enum, conditional presence, value source, and deduplication. If the requirement marks tracking as pending, record it as out of scope instead of guessing.

### Code-Only Evidence Rules

Inspect the latest selected remote refs as source evidence. Read relevant implementation and test files, but do not execute builds, unit/integration tests, app launches, API calls, SLS queries, simulators, real devices, or deployment checks in this workflow. Do not treat the existence of tests as evidence that they pass.

For every ledger row, compare the requirement with the reachable implementation path, including interaction handlers, state transitions, API request/response mapping, final analytics payload, localization lookup and fallback, and failure/retry/cancel/re-entry branches. Mark a row `implemented/fixed` only when the relevant remote source closes its complete acceptance scope. Mark remaining gaps as `未实现`, `部分实现`, or `代码证据不足`. Runtime-only acceptance conditions remain `待验收` and cannot be reported as passed from source alone.

State that this round used remote-source review only and list each repository's selected branch and exact SHA. Do not claim runtime, device, test execution, or deployment verification.

## 5. Report by Platform and Acceptance Dimension

Reply in Chinese when the request is Chinese. Start with the source-only scope, all applicable repository branches and SHAs, and the discovery reconciliation counts. Group results in this order: `服务端`, `Android`, `iOS`, `H5` (when applicable). Under each platform, present separate sections for `功能与交互`, `埋点`, and `多语言`. Use a separate repeated table for every non-empty platform/dimension group.

If the Requirement-Acceptance Three-Category Output contract above applies, use its requirement-grouped, three-category, seven-column output instead of the nine-column template below.

Use exactly these nine table columns:

`# | 平台 | 优先级 | 问题/事件 | 复现步骤 | 当前现象 | 预期 | 影响 | 源码定位`

```markdown
## 可关闭的 Bug

### <平台> · <已完整修复工单数> 项
- <ISSUE_PREFIX>-xxx · <标题>：远程源码覆盖原问题范围，达到代码层可关闭条件。<分支@SHA与定位>

## 仍有问题的 Bug

### 服务端 · <问题数> 项
#### 功能与交互
<本组 9 列表格；无问题时写「无问题」且不输出空表>
#### 埋点
<本组 9 列表格或「无问题」>
#### 多语言
<本组 9 列表格或「无问题」>

### Android · <问题数> 项
#### 功能与交互
<本组 9 列表格或「无问题」>
#### 埋点
<本组 9 列表格或「无问题」>
#### 多语言
<本组 9 列表格或「无问题」>

### iOS · <问题数> 项
#### 功能与交互
<本组 9 列表格或「无问题」>
#### 埋点
<本组 9 列表格或「无问题」>
#### 多语言
<本组 9 列表格或「无问题」>

### H5 · <问题数> 项
#### 功能与交互
<本组 9 列表格或「无问题」>
#### 埋点
<本组 9 列表格或「无问题」>
#### 多语言
<本组 9 列表格或「无问题」>
```

Keep each row tied to one independently actionable root cause. Put an existing `<ISSUE_PREFIX>-xxx` link in `问题/事件`; use `建议新建 · <根因标题>` when no existing issue covers it. Avoid repeating one root cause in multiple dimensions. Put secondary effects in `影响` and place the row under its primary acceptance dimension. Keep row numbers continuous across all platform/dimension tables, sort by `P0 → P3` within each table, and cite `repository @ SHA / path:line` in `源码定位`.

List existing tickets as `可关闭` only when every original description, attachment, and comment item is covered by source evidence. Classify any partial implementation or unverified runtime condition under `仍有问题的 Bug`. A new issue candidate must be distinct from existing tickets after searching the current Plane project. Keep `可关闭` as a recommendation only and never close or change issue state in this workflow.

If a platform/dimension has no code gap, say `无问题` and do not create an empty table. If a row depends on runtime behavior, keep it as `待验收` or `代码证据不足`, never as a pass. Do not claim the feature is fully verified because this workflow checks remote source only.

## 6. Ask Before Creating Plane Bugs

When Step 5 contains new, unmatched bug candidates, present the complete report and then ask once whether to create them in Plane. If the user confirms, ask for the responsible person's name for each involved group: server, Android, iOS, and H5 when applicable. Accept `不涉及` for platforms without candidates. The tester field must be set to the current user (`PLANE_ME_EMAIL`, Plane's `主测试` property). Do not create an issue until both explicit creation confirmation and the required owner names are available. Owner names supplied without confirmation do not authorize creation. Confirmation without owners requires asking for the missing names and waiting. If no new candidate remains, do not ask about bug creation.

Use the configured product display name in Plane bug titles, descriptions, and tables, including text imported from earlier reports. Validate the outgoing payload using the filing reference.

After confirmation and owner resolution, follow [Plane 提单格式与分配](references/plane-bug-filing.md). Create one issue for each non-empty platform × acceptance-dimension table containing new, unmatched root causes; for 埋点 and 多语言 this means one summary issue per requirement × affected platform (never merge across platforms), while 功能交互 keeps one issue per independent problem. Exclude rows already covered by an existing Plane issue. Before creation, recheck for duplicates by requirement, platform, dimension, and root cause. Keep the table rows and links intact in the issue's HTML description, assign the user-provided platform owner, and set `主测试` to the current user. Create with no assignee in a state from `PLANE_INITIAL_STATE`, then PATCH `assignee_ids` and `state_id=<PLANE_ACTIVE_STATE>`; read `/history/` back and require both the assignee-add and state→active activities before reporting success. Never put `assignees`/`assignee_ids`/`state` in the create payload or create directly active, or Plane writes the owner field without the activity/subscriber needed for developer notification. Use `notification_guard.py check/repair` as documented. Read each created issue back and verify title, table rows, priority, type, state, assignee, and tester. Return the Plane links and actual field values.
