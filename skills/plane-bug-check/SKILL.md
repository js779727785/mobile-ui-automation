---
name: plane-bug-check
description: >-
  Use whenever the user mentions the Plane project-management platform at
  the configured Plane host, an issue with the configured issue prefix, or asks
  to search, list, filter, count, summarize, inspect, retest, or manage
  configured project issues, bugs,
  comments, states, or cycles. Trigger for Chinese requests such as「查 Plane」
  「我有哪些 bug」「我的相关 bug 及是否修复」「汇总 bug」「最新统计/进度」
  「重述完整结论和表格」. Reads via the Plane API token, produces the fixed
  bug-summary table for aggregation requests, verifies fixes on
  configured Android and iOS branches (test env → dev, production → prod
  line), and only closes verified 已解决 issues after explicit user confirmation.
metadata:
  short-description: Read, summarize, verify and close Plane bugs
---

# Plane Bug Check

触发：Plane 平台链接 / 配置前缀的工单编号 / bug 截图；或「我有哪些 bug」「我的相关 bug 及是否修复」「涉及我和某人的 bug」；或要求验证、关闭 bug。

Plane Bug 的产品展示名统一使用 `PLANE_PRODUCT_NAME` 配置值。新写的标题、描述、问题表、验收说明及评论都采用该拼写，从飞书或历史工单复用的文字同样处理。引用源码、URL 和路径时保留其真实标识。直接调用写入 API 时先用 `python3 scripts/check_product_name.py < payload.json` 检查最终请求体；`plane.sh comment` 已在发送前执行同一检查。规则作用于本次拟写内容，历史工单按用户指定范围处理。文中的「激活」「已解决」「已关闭」均以 `PLANE_ACTIVE_STATE`、`PLANE_RESOLVED_STATE`、`PLANE_CLOSED_STATE` 的配置为准。


## 运行时输入（缺失先询问用户）

执行前先检查本次所需参数；缺少且会影响结果时，一次性向用户询问，不自行猜测或沿用旧值：

- 目标产品/项目、测试环境 URL、App 包名或 Bundle ID、设备序列号/UDID；
- PRD、UI 原型或测试用例来源，测试范围与跳过项；
- 登录方式、测试账号与验证码/密码（只在当次对话使用，不写入仓库、报告或记忆）；
- Plane 的 base URL、workspace、project ID、issue prefix、token/token 文件、当前用户邮箱、状态名、负责人及自定义字段；
- 仓库清单与分支映射（用户指定优先；未指定时先确认 test/dev/prod 分支）。

非敏感本地配置可放在 `${CODEX_HOME:-~/.codex}/plane/config.env`（`chmod 600`）；token 只放在 `${CODEX_HOME:-~/.codex}/plane/token` 或当次环境变量。仓库只保留 `.example` 模板。

## 0. 请求分流（先判断，再取数；禁止跳过）

| 用户请求 | 必须输出 | 禁止 |
|---|---|---|
| 「我的 bug」「按条件筛选的 bug」「有哪些 bug」 | 纯列表：状态行 → 优先级小组 → 连续编号条目；只列未关闭工单；每条数量必须取 `counts` 的最新结论 | 输出全量 TSV、全量编号表格、已关闭工单清单；沿用旧截图/旧评论数字 |
| 「我的相关 bug 及是否修复」「复测」「还剩余什么」 | 按 `PLANE_ISSUE_PREFIX` 工单逐节报告，明确哪些工单可关闭、哪些仍有问题；剩余项在各自工单节内使用 9 列表 | 只凭工单状态或开发评论判修复；按平台汇总后丢失工单归属 |
| 「剩余问题」「最终问题清单」「查漏补缺」「待修复项」 | 先读 `remaining-issues-report` 的按 bug 分节契约，逐单给出可关闭/仍有问题结论 | 用平台总表或摘要替代工单分节结果 |
| 「汇总 bug / 统计 / 进度 / 最新结论 / 重述完整结论和表格」 | 按 `references/bug-summary-format.md` 输出：最新汇总段落 → 需求×端的三值表 → 较上次快照变化 | 逐单展开、混用按端条目与 Plane 工单张数、沿用旧快照数字或漏写双端计数说明 |

**清单请求中 `mine` / `pair` 只是取数命令，不是输出格式；随后必须对每个未关闭编号跑一次批量 `counts` 取最新结论数量。** 固定输出骨架：

```
激活（N 个：urgent X / high Y / medium Z / low W）
**urgent（X 个）**
1. [标题 | <ISSUE_PREFIX>-xxx](url) — N 项（最新结论摘要），负责人 @姓名
```

完整规则见 `references/remaining-issues-format.md` 的「纯列表格式」；格式冲突时以该节和用户当次明确要求为准。

### 快速查询路径

- 清单优先单次运行 `mine --open` 或 `pair <邮箱> --open`，不要先跑全项目 `tsv` 再筛选。问「我提出/创建的」时加 `--created-by-me`；问某日期之后创建时加 `--created-after=<UTC ISO-8601>`。按用户时区把日期边界换算为 UTC 后传入。
- 缓存未超过 10 分钟时直接使用缓存，过期时脚本自动刷新。要立即取最新 issue 列表时用 `--refresh-issues`，只请求 issue 列表；只有状态、标签、成员、周期等引用数据也需要刷新时才用完整 `--refresh`。
- 先从 `mine` / `pair` 结果筛出未关闭工单，再把所有编号一次传给 `counts <编号...> --verify`。`counts` 并发读取评论，最多同时 10 个，输出顺序与输入一致；不要逐条调用 `counts` / `latest`，也不要为清单逐条读取 `issue --comments`。
- `counts` 为 `-` 时才回退到原始 description。缓存里的描述足够判断时不再请求详情；确需查看描述图片或附件时才读对应 issue。`mine` / `pair` 已带 URL，清单链接优先复用该列，不额外跑 `link`。
- 日期过滤和创建人过滤使用 `mine` 内置参数，不要再对整份缓存手写 `jq` 筛选。完整复测仍按第 2 节读取全部范围和证据。
- 汇总类请求先读 [Bug 汇总格式](references/bug-summary-format.md)，刷新 issue 列表后按同一范围重算；固定输出「最新汇总 → 表 → 较上次快照变化」，不要改成逐单报告或纯文字摘要。

## 1. 读取 bug（只读、用 token，不要开浏览器）

- `scripts/plane.sh tsv [--refresh]` — 全项目一览：`编号 ⇥ 状态 ⇥ 平台标签 ⇥ 优先级 ⇥ 更新日 ⇥ 标题`，截图对照用它
- `scripts/plane.sh mine [--open] [--created-by-me] [--created-after=<UTC ISO-8601>] [--refresh-issues|--refresh]` — 涉及我的 bug：`编号 ⇥ 状态 ⇥ 身份 ⇥ 平台标签 ⇥ 优先级 ⇥ 更新日 ⇥ 标题 ⇥ URL`；身份 = `负责`(assignee) / `创建`(created_by) / `主测试` 等属性角色；`--created-by-me` 只保留我创建的，`--created-after` 按创建时间筛选；`--open` 只看未完成/未取消（本工作流「已解决」属 started 组，会包含在内）
- `scripts/plane.sh pair <邮箱> [--open] [--created-after=<UTC ISO-8601>] [--refresh-issues|--refresh]` — 涉及我和指定成员（交集）：`pair <EMAIL>`
- `scripts/plane.sh issue <编号> [--comments]` — 单条详情（描述、附件、assignee）+ 评论；编号 = `<ISSUE_PREFIX>-xxx` 里的 `111`
- `scripts/plane.sh comments <编号>`、`scripts/plane.sh get <api-path>` — 其他只读查询
- `scripts/plane.sh latest <编号> [--verify] [--json]` — 按 `created_at` 取最新一条评论（不依赖 API 数组顺序）；`--verify` 会解析「最新剩余N个 / 剩余问题（...）内各项之和」与表格数据行数，不一致时退出码 5
- `scripts/plane.sh counts <编号...> [--verify] [--refresh-issues|--refresh]` — 并发批量取每个工单最新“结论性评论”的剩余数量：`编号 ⇥ 最新评论时间 ⇥ 结论评论时间 ⇥ 声明数 ⇥ 表格行数 ⇥ 最终数量 ⇥ OK/MISMATCH`；第 6 列是清单条目必须使用的 N，`-` 表示最新结论未给数量。识别 `当前剩余项无需修复 / 这个已解决 / 不用测 / 全部修复 / 已闭环` 等零剩余结论并返回 0。
- `scripts/plane.sh set-state <编号> <状态名>` — 状态变更（写操作，需用户明确同意）；如重新激活：`set-state <编号> <PLANE_ACTIVE_STATE>`
- `scripts/plane.sh set-cycle <周期名> <编号...>` — 批量加入周期（写操作，需用户明确同意）；如：`set-cycle <周期名> <编号...>`；已在内自动跳过，完成后逐条核验
- `scripts/plane.sh comment <编号> [--file <路径> | <文本>]` — 在 issue 下写评论（写操作，需用户明确同意）；纯文本会自动转成段落 HTML，已含 `<` 则原样写入；写入后回读核验。剩余问题类评论必须是表格（见第 4 节），不能用段落
- `scripts/plane.sh url <编号>` — 生成 issue 短链（无需浏览器）：<URL><编号>
- `scripts/plane.sh link <编号...> [--with-id]` — 按 bug 名称生成可点 Markdown 链接 `[名称](url)`；`--with-id` 追加 `｜<ISSUE_PREFIX>-xxx`。回报里贴链接直接用它的输出
- `scripts/retest_scope_guard.py --issue /tmp/issue-<编号>.json --ledger /tmp/<workspace>-retest-<编号>.json` — 复测范围下限校验：账本行数必须覆盖原始 description 表和最大全量清单；`SCOPE_TOO_NARROW` 时禁止写评论/激活
- 缓存 10 分钟（`~/.cache/plane/<workspace>.json`）；`--refresh-issues` 只刷新 issue 列表，`--refresh` 强制刷新完整缓存

### 1.1 剩余问题取数硬规则

Plane 评论 API 的返回顺序不是契约，数组首尾都不可信；必须按 `created_at` 判断最新结论。

- 单条工单需要查看最新评论时，按 `created_at` 取最大值：`scripts/plane.sh latest <编号> --verify`；禁止用 `comments[-1]`、`comments[0]` 或肉眼顺序判断最新。清单批量计数由 `counts <全部编号> --verify` 统一处理。
- 清单/批量汇总统一用 `scripts/plane.sh counts <编号...> --verify`：它按 `created_at` 从新到旧找最新“结论性评论”（含 `最新剩余N个`、`剩余问题(...)` 或问题表格），避免最新闲聊评论覆盖旧结论；第 6 列即清单条目必须使用的 N。
- `counts` 返回 `-` 时：若工单状态为 `已解决`，且最新评论明确说“已解决 / 无需修复 / 不用测”，按 `0 项（已解决）` 处理；若只是“服务端已解决”等部分结论，不得直接按 0，需在摘要标注范围。
- 同一工单有多轮复测时，以 `created_at` 最新的评论为当前口径；该条中的「最新剩余N个」或「剩余问题（...）」计数即为最新结论，更早的同名结论自动视为 superseded。**但最新结论只用于报“当前剩余几项”，不能反过来把复测范围缩小到这几项。**
- 清单/批量报数统一跑一次 `counts <全部编号> --verify`，它按 `created_at` 选择每单最新结论并校验声明数与表格行数；不要再逐单补跑 `latest --verify`。单条评论详情和写评论前后仍用 `latest --verify`；`MISMATCH` 时停止报数/写评论，重新读评论或向用户确认。
- 写评论前和写评论后各跑一次 `latest --verify`；若期间出现更新评论，以更新者为准，并在回复中说明旧结论被 superseded。
- 「开发说已修复」、修复 commit、单测存在都不是闭环证据；必须回到 `文件:行号` + 最终 payload 复核。

### 1.2 复测范围下限（硬性）

**“最新剩余 N 个”是剩余项清单，不是工单全量范围；它不能覆盖、替代或缩小原始 description 行和更早的全量清单。**

每次复测先算范围下限，再写账本：

1. `description_rows`：工单原始 description 表格行数；图片/附件里的表格另算来源。
2. `max_full_list_rows`：全部评论中最大的 9 列全量清单行数（`# | 平台 | 优先级 | 问题/事件 | …`）。
3. `latest_residual_rows`：最新剩余表行数（新评论用九列，历史四列继续可读）。
4. **`scope_floor = max(description_rows, max_full_list_rows)`**；账本 `requirements` 行数必须 `>= scope_floor`，且必须包含 `latest_residual_rows` 的每一项。少于下限时只能继续补审计，不得写评论、不得激活、不得报“已修复/0 剩余”。

图片/附件评论是范围种子，不是“无结论闲聊”。`counts` 只解析文本表，遇到只发截图、不写表格的评论会返回旧结论；必须打开/读取图片或附件，把其中新增项并入账本，再决定是否更新剩余表。禁止用 `counts` 的旧数字覆盖截图里的新增项。

写评论前必须运行：

```bash
bash scripts/plane.sh issue <编号> --comments > /tmp/issue-<编号>.json
python3 scripts/retest_scope_guard.py --issue /tmp/issue-<编号>.json --ledger /tmp/<workspace>-retest-<编号>.json
```

返回 `RETEST_SCOPE_OK` 才允许进入 `audit_ledger_check.py` 和写回。这个 guard 与 `counts` 的分工：`counts` 回答“当前剩余几项”，`retest_scope_guard` 回答“这轮到底必须核多少项”；两者不能互相替代。

判定“0 剩余”时，账本里的每一行都必须有 `compliant` / `not_applicable` 结论和最终 payload/回归证据；`defect`、`partial`、`insufficient_evidence`、`conflict`、`pending_acceptance` 都必须进入剩余表，不能从分母里消失。开发文档里的“已修复/不改/需求冲突”只能作为线索，不能把对应行直接从范围中删除。

固定信息：workspace、项目、工单前缀、产品展示名和当前用户均来自本地 Plane 配置（见 `config/plane.env.example`），不得在文档中硬编码。
令牌：`PLANE_API_TOKEN` 或 `PLANE_TOKEN_FILE` 指定的文件（建议权限 600），仅作 `X-Api-Key`。首次使用：在 Plane「设置 → API tokens」生成令牌写入该文件。不要打印令牌、不要写进任何仓库；401 时让用户重新生成。迭代(cycle)归属：读用 `GET /cycles/<id>/cycle-issues/`（v1 可读），写周期用内部 `POST /api/workspaces/<ws>/projects/<pid>/cycles/<id>/cycle-issues/`（`set-cycle` 已封装并含核验）。
纪律：**全程只用 token + curl，不打开、不操作用户的 Chrome/浏览器**（除非用户明确要求）。只发 GET，唯一例外是第 4 节的 `comment` / `close` / `set-state` / `set-cycle`（需用户明确同意）。

## 输出规范（回报必须遵守）

- 可点链接的文本用 **bug 名称（标题）**，不要只写编号：`[【需求简称】问题标题…](url)`；需要带上编号时写成 `[名称｜<ISSUE_PREFIX>-xxx](url)`（编号保留在链接文本内）。禁止把 `<ISSUE_PREFIX>-xxx` 写成无链接的纯文本
- `tsv` / `mine` / `pair` 输出末列已自带完整 URL，列表直接复用；只有没有标题和 URL 的编号集合才调用 `scripts/plane.sh link <编号...> --with-id` 批量生成链接
- 单条可用 `scripts/plane.sh url <编号>` 生成短链
- 纪律：全程只用 token + curl 读取/写入，**不要打开或操作用户的 Chrome/浏览器**（除非用户明确要求）
- **「我的 bug / 按筛选条件的 bug / 有哪些 bug / 剩余 bug」默认是清单请求**：固定三层结构「状态 → 优先级 → 具体 bug」，先按项目配置的工单状态分组，每个状态内再按优先级分小组（`urgent → high → medium → low`，`none` 最后）。**清单请求不做代码核验，但必须读最新结论评论：先 `mine` / `pair`，再对每个未关闭编号跑 `counts`，条目数量取第 6 列；禁止跳过、禁止沿用旧截图/旧评论。** 只有用户明确问「是否修复 / 复测 / 还剩余什么」时才进入代码核验流程。
- 用户指定标题前缀、标签或关键字时按其筛选；未指定筛选条件时列我涉及的全部未关闭工单。
- 清单固定写成：状态行 `激活（N 个：urgent X / high Y / medium Z / low W）` → 优先级小组 `**urgent（N 个）**` → 条目 `1. [标题 | <ISSUE_PREFIX>-xxx](url) — 剩余项摘要`；状态行括号内的总数与各档数量、条目 `—` 后的括号摘要都必须按本轮最新的剩余问题结论重新统计并回填，不得机械沿用旧括号；摘要写子项数量与构成（高/中/低或未修复/部分修复），知道负责人时追加 `，负责人 @姓名`。不要在回答里写「工单内尚无我的评论 / 我的复测评论 / 我还没评论」这类元话术。完整模板见 `references/remaining-issues-format.md` 的「纯列表格式」，所有会话默认沿用该格式。
- **禁止把 `mine` / `pair` 的 TSV 原样或改造成“按编号的全量表格”作为答案**；清单请求只输出三层结构，已完成/已关闭工单默认不列。
- 清单条目数量优先级：① `counts` 第 6 列（最新结论评论的声明数/表格行数）；② 为 `-` 时才用工单原始描述的条目数，并标注 `（原始描述；最新评论未给数量）`；③ 仍无法确定则写 `数量待确认`。**任何情况下都不得沿用旧截图、旧评论或上一轮列表的数字。**

### 剩余问题列表格式 + 评论 @ 规则（默认；用户问「还剩余什么问题 / 是否完整修复」或「已解决 bug 复测」时）

**维护入口：`references/remaining-issues-format.md`**（要改格式/规则只改该文件，本处只留摘要）。要点：

- 先刷新每个相关仓库的远程分支并分别报 SHA。测试环境默认所有配置的服务端仓库为 `origin/test`，Android/iOS 为 `origin/dev`；线上/生产各适用仓库为 `origin/master`。用户指定分支或范围时优先按其指定值；缺少远程仓库/分支要报告，不得回退替代。
- 开头一行基线；每个 bug 一节：`N. <ISSUE_PREFIX>-xxx <名称>` → `整体：<是否完整修复 + 结论>` → `剩余问题（X 项未修复 + Y 项部分修复）` 表格，直接使用最终报告中属于该工单的九列原行→ 末行 `已闭环（不再列）：…`。
- 只列仍未闭环的项；按实际情况标记源码、模拟器、真机或待验收。
- **用户说「评论」时**：把剩余问题写回对应工单评论，并按「标题优先、再看剩余端」自动 @ —— 优先使用当前负责人或用户提供的负责人映射，不猜测成员；标题明确单端时只 @该端负责人，标题不带端时按剩余问题表实际出现的端选择负责人，仍有歧义时先询问用户。**若复测仍有剩余问题，评论回读通过后立即执行 `set-state <编号> <PLANE_ACTIVE_STATE>`（已是激活状态则跳过），并回读状态**；无剩余问题不激活。写法见 references 的「评论与 @ 提及规则」，评论与状态都要核验。

## 2. 工作流：我的 bug 清单 → 先出清单；要求复测 → 再核验

用户只问「我的 bug / 按筛选条件的 bug」时，只出「状态 → 优先级 → 具体 bug」清单，不做代码核验，但必须先取每条最新评论的剩余数量；用户明确问「我的相关 bug 及是否修复 / 复测 / 还剩余什么」时，才跑完整个核验闭环：

1. 取列表：`mine --open`（涉及某人时用 `pair <邮箱> --open`）
   - 清单请求：把所有未关闭编号一次传给 `counts <编号...> --verify`，按第 6 列回填数量；再按 `references/remaining-issues-format.md` 的「纯列表格式」输出「状态分组 → 组内优先级排序」清单。不查仓库、不展开剩余问题表；`counts` 为 `-` 时按原始描述回退并标注来源。
   - 复测请求继续第 2 步。
2. **统一复测范围**：先跑 `latest <编号> --verify` 锁定最新口径，再逐条读全部评论，把三类问题合并进账本——① 工单原始问题（描述 + 图片/附件）；② 评论里追加的问题（「未生效 / 还有 / 没修好 / 剩余」，以及上一轮复测列出的项）；③ 上一轮已结论项（防回归）。三类一视同仁。最终按 `可关闭的 bug`、`仍有问题的 bug` 分节，逐个工单给结论；每个仍有问题工单只列本单的剩余 9 列表。评论里的「未生效 / 还有」是重点回归线索。最新评论的声明数与对应工单表格行数不一致时不得继续报数
3. 定平台与仓库：平台看标签；无标签时结合内容判断，拿不准两端都查并说明。Android、iOS 与服务端仓库使用用户或项目配置的仓库清单；按问题链路定位责任仓库并说明不适用项。PUSH 类问题 App 端只看展示逻辑，触发/投递在后端，注明检查范围。
4. 定环境：默认测试环境使用服务端各模块远程 `origin/test`、Android/iOS 远程 `origin/dev`；用户说「线上/生产/prod」时所有适用仓库使用远程 `origin/master`。逐仓库 fetch 并报告精确 SHA；分支不存在时报告缺口，不替换分支。保持工作树不动，用 `git show <sha>:<path>`、`git grep <sha>`、`git log -S`、`git log origin/<branch> --grep='<ISSUE_PREFIX>-<编号>'`
   - 复测默认是远程源码静态审查。可读测试代码作为覆盖线索，但不运行 `xcodebuild`、Gradle、单测/集成测试、应用、模拟器、模拟设备、真机、业务 API 或 SLS 查询；不得因为测试 target 可运行而自动扩大到运行验证。用户明确要求运行某类验证时才进入该类验证。
5. 找修复证据：优先提交信息带编号的提交；没有编号就按关键词、行为或调用链定位，并说明提交与工单条目的对应关系。
6. 回报：测试/复测结论按 `references/remaining-issues-format.md` 的图 2 输出，逐工单标题和独立 9 列表格呈现；不使用平台总表、四列表或单行结论代替。可关闭工单写关闭依据，仍有问题的工单标题下直接接本单表格。链接、当前状态、环境@SHA、证据级别及未覆盖项放入全局基线或表格后的简短说明。
7. 证据口径：静态代码存在 ≠ 真机验证；区分静态代码 / 单测 / 真机运行 / 部署，没有运行时证据不要写「完全验证通过」；有真机复测疑虑的要在结论里提醒
8. 若某条仍有未闭环项，用「第 4 节 · 剩余问题评论写法」的**表格格式**写回对应 issue（需用户明确同意）；评论回读通过后同时把工单置为「激活」（已是激活则跳过），不要只把细节留在聊天里，也不要写成一段话

### 多工单复测的覆盖内提速

- 多工单复测先一次性获取匹配工单编号；仅当需要最新剩余计数时，所有编号一次传给 `counts ... --verify`。清单计数不能替代完整复测所需的逐单 description、附件和全部评论。
- 先按 Plane 当前状态筛选。没有“已解决”工单时，只报告最新状态并结束，不读取需求文档、评论全文或仓库，不运行审计账本。
- 对需要完整复测的工单，一次 `issue <编号> --comments` 快照同时读取描述和全量评论；从同一快照核对最新评论、旧全量表和范围下限，不再对同一工单重复调用 `latest` / `counts`。`counts` 仅用于清单数量或未进入完整复测的工单。
- 对相互独立的工单详情读取可使用有界并发，最多 5 单同时读取。保留每单成功/失败结果，按工单编号及评论 `created_at` 归并；读取失败时只补读失败项。
- 按 `repository + remote ref` 为本轮建立一次远程快照。多个工单涉及同一仓库和 SHA 时，共享源代码检索和实现路径证据；每个工单仍单独建账本、核对原始范围、评论增量、回归场景和最终结论。每单单独通过范围校验后才可评论或激活。
- 同一轮只复用已记录的远程 SHA 和源码定位，不跨轮次复用结论。最终对话与评论直接从逐单账本生成，避免重新整理时遗漏行。

### 2.1 埋点/分析类工单的强制前置

标题、标签或内容涉及埋点、事件、参数、触发时机、去重、归因、Firebase、AppsFlyer、SLS 时，读取 `neotest-tracking-gap-audit` 的覆盖规则并按其源码静态模式复测。除非用户明确要求检查 SLS/运行时上报，否则不查询 SLS、不运行 analytics CLI；追到代码中的参数序列化/Mapper 边界，并把实际入仓状态标为未观测。硬性要求：

1. **范围权威顺序**：最新需求 revision → 验收矩阵 → 工单 description/图片/附件 → 全部评论/上一轮复测。Plane 表格是种子，不是范围上限；不得只按工单行数说「N 项已修复」。
2. **覆盖账本与发现对账**：先归一化、去重、合并所有来源，再写成 JSON 并通过 `python3 ../neotest-tracking-gap-audit/scripts/audit_ledger_check.py --ledger <path>`；账本必须记录 `pass_1 / adversarial_pass / final_reconcile` 三轮和 `meta.discovery`（首轮数、最终数、新增根因、合并、排除）。对账「需求条数 / 工单条数 / 去重后条数 / 已修复 / 部分修复 / 未修复 / 证据不足」。校验失败时继续补审计，不得给整体结论、写评论或激活工单。
3. **追代码可证明的最终 payload**：源码字段存在不等于闭环；静态追 `参数构建 → Mapper → 最终序列化`。类型和枚举以序列化代码为准；客户端业务键和平台 Mapper 去重键都要核。SLS/Firebase/AppsFlyer 的实际接收与下游入仓只在用户明确要求运行时数据时查询。
4. **单独核自动路径**：自动续购、恢复、补偿、回调、重试、缓存、前后台切换、登录回跳都可能绕过「用户主动操作」语义，必须与真实用户路径分开检查。
5. **「已修复」评论不是证据**：开发/他人的一句「已修复」不能作为闭环依据；必须给 `文件:行号` / commit / 分支@SHA 与需求条目的对应。
6. **回归环和第二遍反证**：每个旧问题核原复现路径 + 相邻失败/取消/回退 + 相邻重复进入/重试/恢复 + 最终 payload/平台去重 + 另一端/另一入口；修复 commit 不能单独判「已修复」。完成第一遍后必须检查所有调用点、提前 return/guard、失败/重试/恢复分支、另一入口/渠道/平台，再完成最终归并轮；新增发现计入本轮剩余项变化，后续轮次发现更多问题是正常扩圈。
7. **ID 生命周期与状态机**：逐项核对曝光/会话/意图/请求/订单/事件 ID 的创建、首个消费者、持久化、复用、重建、清空、透传和下游去重；走完“进入 → 处理中 → 成功/失败/取消/返回 → 移除 → 重进/重试/恢复 → 前后台/进程重建”。重点检查有效曝光 ID 生成晚于点击、面板重进复用旧展示实例、选档未生成购买意图、系统返回/遮罩关闭绕过退出决策。
8. **字段语义与最终 payload**：渠道与支付方式分开；`exit_type`、`login_state`、订单状态等同义枚举必须统一；已确认失败不能写 `unknown`；追到序列化器/Mapper/SDK/SLS 最终值。Parser 或中间结构有值不算闭环，总体结论不能建立在其上。
9. **纠错写回与误报闭环**：上一轮评论范围过窄时，发新的纠正评论，明确写出旧评论被 superseded；不删除、不修改历史评论。其他对话/截图给出的问题只作线索，逐条独立核验；不成立项写入「已闭环」和 `excluded_candidates`，给最终 payload 证据，后续轮次不得再次传播。
10. **输出发现对账**：聊天回报和 Plane 评论的覆盖摘要都必须写 `发现对账：首轮 X → 最终 Y；新增根因 Z；合并 M；排除 R；轮次 pass_1 / adversarial_pass / final_reconcile`；X ≠ Y 时解释扩圈来源。禁止只报最终数字或只复述第一轮结果。

## 3. 单条 bug / 截图对照

- 截图 → 先 `tsv` 对照编号；单条 → `issue <编号> --comments` 读全部信息（含附图与评论）
- 验证步骤同第 2 节 3~5；回报：① 一句话 bug 说明 ② 结论行

## 4. 写操作：评论 / 状态变更 / 周期（需用户明确同意）

**同意门禁**（所有写操作）：必须由用户在对话中给出明确指令（如「关闭 <编号>」「激活 <编号>」「评论」）；未经同意不得变更任何 issue 状态；批量操作前先列清单确认。**复测仍有剩余问题时，用户说「评论」即同时授权评论和必要的激活状态变更；无剩余问题不激活。**

- `scripts/plane.sh comment <编号> [--file <路径> | <文本>]` — 在 issue 下写评论（如「把剩余问题评论到 216」）；写入后回读核验落位正确
- `scripts/plane.sh close <编号>` — 关闭：仅允许「已解决 → 已关闭」（核验修复后使用；脚本内置校验，其他状态直接拒绝）
- `scripts/plane.sh set-state <编号> <状态名>` — 任意状态流转（如从关闭状态重新激活或转其他测试状态）；脚本校验状态名存在并打印 旧→新 迁移
- `scripts/plane.sh set-cycle <周期名> <编号...>` — 批量加入周期：已在周期内的自动跳过，写入后逐条核验 ✔

回报格式：`<ISSUE_PREFIX>-xxx ：「旧状态」 → 「新状态」 ✔`；多条列清单汇总；之后可用 `issue <编号>` 或 `tsv` 复查。

### 4.1 创建 Bug 的通知守护（所有 Codex 提 Bug 必须遵守）

**结论口径**：Plane `assignees` + `state → 激活状态` 活动存在，只证明 Plane 站内通知链路已具备；外部通知中继（如配置的聊天机器人或 Webhook）是否送达属于独立链路，必须单独标 `unverified`，不能用活动存在冒充已送达。

**根因**：v1 创建请求同时带 `assignees` 和激活状态时，Plane 可能只把负责人写入字段，不生成 `assignees` 活动，也不建立 `IssueSubscriber`；创建即激活又没有后续 `state` 活动。历史只有 `created` 时，开发收不到通知。手动在 UI 创建会产生 `created → assignees → state`，所以能通知。

**唯一允许的创建契约**：

1. 创建 payload 不带 `assignees` / `assignee_ids` / `state`，只带 `state_id=<PLANE_INITIAL_STATE>`。
2. 创建成功后，用内部 API `PATCH .../issues/<id>/` 写入 `assignee_ids`，并把 `state_id` 更新到 `<PLANE_ACTIVE_STATE>`；两项都要产生真实活动。
3. 回读 `/history/`，必须同时存在 `assignees` 新增活动和 `state → <PLANE_ACTIVE_STATE>` 活动；缺失时 fail closed，不得报告提单成功。

Codex 提 Bug 只能走 `feishu-bugs-to-plane/scripts/filing.py submit` 或完全相同的契约；禁止再用 v1 `/api/v1/.../issues/` 一次写入负责人和激活状态。需求审计等流程引用 `references/plane-bug-filing.md` 时同样受此约束。

**校验与补发**：

- `python3 scripts/notification_guard.py check <编号>`（或 `scripts/plane.sh notify-check <编号>`）：只读校验负责人新增活动和激活活动，缺失时返回非零。
- `python3 scripts/notification_guard.py repair <编号> --owner <姓名>`（或 `scripts/plane.sh notify-repair <编号> <姓名>`）：显式补发，会先移除/重加负责人并做状态回环，**会给该负责人发新通知**。只在用户明确同意补发且对象确认后使用。
- `python3 scripts/notification_guard.py self-test`：无网络契约自检；改动创建逻辑后必须跑。
- 创建前可用 `preflight` 拒绝携带负责人或直接激活的 payload。

复用旧工单时同样执行 history 校验：字段正确但缺活动必须失败并提示 repair，不能显示 `activity_verified=true`。

### 4.2 新增 Bug 的分类与汇总（需求测试/复测）

用户明确授权提单时，按 `references/remaining-issues-format.md` 的「新增 Bug 分类与汇总」执行：按需求固定分 `功能交互`、`埋点`、`多语言`，使用七列表格；`功能交互` 每个独立根因单独 1 张，`埋点`、`多语言` 各按「需求 × 端」汇总，Android/iOS/H5 不跨端合并，两类也不互相合并，同一端多个同类问题仍只 1 张汇总单，某端无问题不建空单。真机标题带 `真机测试`；先查重，旧单仅在被对应端新汇总单覆盖并回读后按授权关闭。

### 剩余问题评论写法（写回 issue 时的默认格式）

评论和对话报告统一按 `references/remaining-issues-format.md` 的截图版式执行：评论一张工单一条，先真实 @ mention，再用 `<ISSUE_PREFIX>-xxx · 平台/模块标题` 做标题，标题下直接接本工单完整 9 列问题表。对话中多张工单逐单标题、逐单表格，标题下直接接表格，编号跨表连续。标题不加序号，不在剩余问题标题与表格间添加状态/计数段落。不要改成平台总表或四列表。

从已交付报告中按平台和类别筛选本单行，直接复用原编号、九列内容和源码链接。表头、示例、零剩余格式和 @ 规则见 [剩余问题评论格式](references/remaining-issues-format.md)。

通过 `scripts/plane.sh comment <编号> --retest --file <HTML文件>` 写结论。用户要求补全本轮自己的原评论时，用 `--retest --edit <原评论UUID> --file <HTML文件>` 原位更新。命令在发送前校验表头、逐行字段和计数，写后按工单及评论 ID 回读，比对各单元格、源码链接、@ 对象和正文，再按已授权的流程处理状态。`latest --verify` 和 `counts --verify` 用于核对最新数量。
