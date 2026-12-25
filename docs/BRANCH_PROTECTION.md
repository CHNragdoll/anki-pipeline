# main 分支保护与合并流程

维护者允许 Codex 在已授权的任务范围内审核并合并 PR，无需逐一询问。仅限本地的指令仍然有效。

## GitHub 已启用的规则

2026-10-02（Asia/Shanghai），在 `CHNragdoll/anki-pipeline` 的 `main` 分支启用以下保护，并通过独立 GET 回读核对。机器记录见 [branch-protection-verification.json](branch-protection-verification.json)。

| 规则 | 实际设置 | 作用 |
|---|---|---|
| 必须经过 PR | `required_pull_request_reviews` 已配置 | 禁止直接向 `main` 推送。 |
| 必须通过两项检查 | `test (3.11)`、`test (3.13)`，绑定 GitHub Actions app `15368` | 同名外部状态不能替代该 app 的检查。 |
| 基础分支必须最新 | `strict: true` | PR 必须与最新主分支一起满足检查。 |
| 管理员也受保护 | `enforce_admins: true` | 管理员身份不免除以上规则。 |
| 禁止强制推送 | `allow_force_pushes: false` | 防止改写主分支历史。 |
| 禁止删除 | `allow_deletions: false` | 防止删除主分支。 |
| 讨论必须解决 | `required_conversation_resolution: true` | 未解决的审查讨论会阻止合并。 |

记录时 GitHub 必需的审批人数为 **0**。同一账号不能批准自己创建的 PR。代理自行检查变更不计作 GitHub 独立审批。

## Codex 每次合并前的执行规则

按 [AGENTS.md](../AGENTS.md) 核实任务范围、最新基线、实际差异、检查结果和审查讨论。变更后重新核验，有阻塞时保留 PR 并报告。不得绕过保护。合并后核对远端提交和 CI。发布、部署、数据迁移仍按各自授权范围执行。

## 记录和时间边界

- 正式版发布 PR [#5](https://github.com/CHNragdoll/anki-pipeline/pull/5) 在本次保护要求提出之前已合并；它使用当时明确的正式发布授权。
- `v3.0.0` annotated tag 固定在该合并提交 `7d5c61f6bd4b656df92298605d78331314029e4f`，不会因为随后添加规则而移动。
- 本页描述保护启用时的实际设置。后续应在合并前再次读取远端保护与检查，不能用这份历史记录代替实时状态。
- 本次规则只针对这个仓库的 `main`，不表示配套 `exam-library` 仓库也已配置保护。
