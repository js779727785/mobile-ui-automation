# 运行时输入与本地配置

这些 skills 是可移植的通用能力，不绑定具体产品、测试账号、内部环境、Plane 项目或负责人。每次执行时，缺少会影响结果的输入就先向用户询问，不猜测、不沿用历史默认值。

## 1. 通用输入规则

- **缺失先问**：账号、验证码/密码、测试环境、App 包名/Bundle ID、设备序列号/UDID、PRD/UI 原型、测试范围、仓库与分支映射、Plane 配置等，缺少时一次性向用户确认。
- **凭据只用于当次执行**：账号邮箱、验证码、密码、Cookie、API token 不写入仓库、报告、skill 文件或长期记忆；报告中用匿名角色或别名。
- **非敏感配置可本地保存**：用户确认后，可保存在 `${CODEX_HOME:-~/.codex}/plane/config.env`，权限设为 `600`。仓库只保留 `config/plane.env.example`。
- **Token 单独保存**：`${CODEX_HOME:-~/.codex}/plane/token`（`chmod 600`）或当次环境变量 `PLANE_API_TOKEN`。不要写进 `config.env`、shell 历史或报告。
- **环境变量优先**：同名环境变量覆盖本地配置文件，便于临时切换项目或环境。
- **路径可显式覆盖**：可用 `PLANE_CONFIG_FILE` 指定另一份本地配置；敏感文件必须留在仓库目录之外。
- **不猜测分支/负责人**：仓库分支映射、Plane 负责人、主测试、状态名、自定义字段等按用户当次指定；未指定且会影响写入时先询问。

## 2. 常见输入清单

| 场景 | 需要用户提供的输入 |
|---|---|
| Android/iOS 真机测试 | 平台、设备/序列号/UDID、App 包名/Bundle ID、环境、登录方式与账号/验证码、PRD 与 UI 原型、范围/跳过项、是否允许提单 |
| 需求实现审计 | PRD/UI、平台范围、仓库清单、分支映射、是否包含 H5/服务端、是否允许提单 |
| 埋点审计 | 需求与跟踪表、平台、目标版本、SLS/运行时查询参数（仅显式要求时）、代码仓库与分支 |
| Plane 查询/汇总 | Plane 配置、当前用户邮箱、查询范围/日期/负责人、是否需要刷新缓存 |
| Plane 提单/复测 | 上述 Plane 配置 + 状态名、主测试字段、缺陷类型、平台负责人、是否允许写评论/改状态/关闭 |

## 3. Plane 本地配置

```bash
mkdir -p "${CODEX_HOME:-$HOME/.codex}/plane"
cp config/plane.env.example "${CODEX_HOME:-$HOME/.codex}/plane/config.env"
chmod 600 "${CODEX_HOME:-$HOME/.codex}/plane/config.env"
```

在编辑器中填写 `config.env`，然后创建 token 文件（同样仅本地）：

```bash
mkdir -p "${CODEX_HOME:-$HOME/.codex}/plane"
touch "${CODEX_HOME:-$HOME/.codex}/plane/token"
chmod 600 "${CODEX_HOME:-$HOME/.codex}/plane/token"
```

把 token 粘贴进该文件并保存。不要把 token 发到聊天、提交到 Git 或写入报告。

### 配置项

| 变量 | 用途 |
|---|---|
| `PLANE_BASE` | Plane API 基址，例如 `https://<PLANE_HOST>/api/v1` |
| `PLANE_WEB_BASE` | Plane Web 基址，用于生成工单链接 |
| `PLANE_WORKSPACE` | workspace slug |
| `PLANE_PROJECT_ID` | project UUID |
| `PLANE_ISSUE_PREFIX` | 工单编号前缀，用于展示和生成链接 |
| `PLANE_ME_EMAIL` | 当前用户邮箱，用于解析“我的/相关”工单和主测试 |
| `PLANE_CONFIG_FILE` | 可选，覆盖本地 `config.env` 路径 |
| `PLANE_API_TOKEN` | 可选，当次环境变量 token；优先于 token 文件 |
| `PLANE_TOKEN_FILE` | token 文件路径，默认 `~/.codex/plane/token` |
| `PLANE_CACHE_FILE` | 可选，Plane 查询缓存路径 |
| `PLANE_CACHE_TTL` | 可选，缓存有效期秒数，默认 `600` |
| `PLANE_ACTIVE_STATE` | 激活状态名 |
| `PLANE_INITIAL_STATE` | 创建后、激活前的非激活状态名 |
| `PLANE_RESOLVED_STATE` | “已解决”状态名 |
| `PLANE_CLOSED_STATE` | “已关闭”状态名 |
| `PLANE_CLOSE_FROM` | 可选，允许关闭的源状态；默认取 `PLANE_RESOLVED_STATE` |
| `PLANE_CLOSE_TO` | 可选，关闭后的目标状态；默认取 `PLANE_CLOSED_STATE` |
| `PLANE_TESTER_PROPERTY` | 主测试自定义字段名 |
| `PLANE_BUG_TYPE` | 缺陷类型名 |
| `PLANE_PRODUCT_NAME` | 提单时使用的产品展示名 |
| `PLANE_FORBIDDEN_PRODUCT_NAMES` | 可选，禁止出现在新建文本中的旧名称，逗号分隔 |
| `PLANE_PROPERTY_NAMES` | 可选，自定义属性 UUID -> 名称映射（JSON） |
| `PLANE_REQUIRE_NOTIFICATION_ACTIVITIES` | 是否启用两阶段创建和活动回读校验 |

## 4. 埋点运行时查询配置

`neotest-tracking-gap-audit` 的静态审计不依赖日志后端。只有用户明确要求 SLS/运行时观测时，才配置外部追踪适配器与日志查询脚本；仓库不内置公司内部包、脚本路径、project 或 logstore：

| 变量 | 用途 |
|---|---|
| `TRACKING_AUDIT_MODULE` | 外部追踪适配器 Python 模块名；提供日志平台过滤、需求评估等接口 |
| `TRACKING_SLS_SCRIPT` | 用户本地日志查询脚本路径；脚本需支持 `search <project> <logstore> <query> --from ... --to ... -n ... -f ...` |
| `TRACKING_SLS_PROJECT` | 日志查询 project（如适配器未提供默认值） |
| `TRACKING_SLS_LOGSTORE_TEST` | 测试环境 logstore |
| `TRACKING_SLS_LOGSTORE_PROD` | 线上环境 logstore |

变量模板见 `config/tracking.env.example`；复制后放在仓库外或仅通过当前 shell 导出，不要把实际值写入 Git。

缺失适配器或上述配置时，脚本会明确报错退出，不会回退到任意内部工具路径。

外部适配器模块需提供以下通用接口（名称固定，内部实现由用户本地掌握）：

- `filter_logs_by_platform(rows, platform)`：按平台过滤日志行；
- `collect_private_param_sources(row)`：返回该日志行可观测到的参数键值；
- `TrackingRequirement(...)`：构造需求对象，支持 `event`、`private_params` 等参数；
- `evaluate_requirement(requirement, logs)`：返回含 `missing`、`covered` 属性的结果；
- 可选：`SLS_SCRIPT`、`DEFAULT_PROJECT`、`LOGSTORE_BY_ENV`、`python_executable()`。

日志查询脚本需支持 `search <project> <logstore> <query> --from <开始> --to <结束> -n <条数> -f <字段列表>`，并按行输出 JSON。

## 5. 缺失时的处理

脚本遇到缺失配置会给出所需变量名并退出，不会尝试连接未知项目或使用内置默认值。此时 skill 应向用户询问缺失项，再继续执行。
