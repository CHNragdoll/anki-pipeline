# 官网公告中心

本地实现基线：`5c8ffa35fc561e695c7a9f0495fe4e08a97f2c45`，部署状态必须另行核验。官网（kaoyan.dad.ac.cn 及旧 GitHub Pages）使用公开的 `library/news.json`，私有统计站由现有 Cloudflare Worker 提供身份门禁。公告接口完全不读取 `OWNER_REPORTS`，也不会请求、写入或公开私有统计数据。

## 内容与展示

- 唯一公开站内公告来源：`scripts/library/announcements.json`；`version: 1`，`manual` 数组最多 100 条，`carousel` 是显式所选 ID 顺序，0–5 条，未选择的公告永不被自动加入。
- 手工记录字段：`id`（持久唯一）、`category`（公告、资料更新、维护通知）、`title`、`summary`（纯文本，可换行）、`href`（可选 HTTPS 域名或官网根路径）、`created_at`（UTC ISO 8601 首次提交时间，之后不可改）、`expires_at`（UTC 时间或 null；晚于 created_at）、`discussion`（明确 Discussion 编号或 null）、`hidden`。
- 关联号码以 `site:<id>` 为规范 ID；未被关联的原生 Discussion 用 `discussion:<number>`。关联项隐藏或到期时，官网只隐藏合并后的项目；原讨论仍在 GitHub。只有一个站内记录可关联同一讨论。全量列表按 created_at 倒序，而首页精选按 `carousel` 顺序。1 条静态，2–5 条轮播，支持上一条、下一条、暂停、焦点/悬停/页面不可见暂停；减少动态效果时自动播放关闭。公告关闭/到期不会删除历史提交，不能用来保密。
- 旧横条“2027 年 408 计算机、396 经综真题与详解已更新（回忆整理版）”从 [f11d6d047](https://github.com/CHNragdoll/anki-pipeline/commit/f11d6d04750ab8b160b0dce3e6422d557858aeba) 对应 2026-12-22 12:26:52Z 发布记录迁为站内历史公告，保留原真题入口。首次精选为维护者授权的 2026-12-29 预告，午夜（北京时间）到期；不宣称资源已发布。
- `scripts/library/sync.py` 只接收 GitHub Announcements 分类，用创建而非更新时间。API 异常或数据无效时停止部署，不用空 Discussion 列表覆盖已有官网。原问题反馈和资料更新标签、资源详情勘误、下载数据及 private/public stage 投影保持原口径。
- 到期项在常规构建和访客加载时均不展示。没有单独的定时生产写入凭据或后台定时发布：一条公告先走 PR 审核与构建，过了到期时间不会被重新展示。隐藏/到期条目和未合并候选内容仍属于公开仓库，不允许记录敏感信息或私有草稿。

## 维护与发布

通过 owner dashboard 的“公告管理”编辑站内记录、关联已同步的 Discussion、选择和排序精选项、查看纯文本预览，点击“提交发布申请”。接口 `/api/v1/announcements` 允许认证者 GET/HEAD、仅同源 POST。所有其他非认证流程的非 GET/HEAD 路由保持拒绝。既有 OAuth identity-only、数字 owner ID（114509813）保持不变。

`POST` 要求当前会话 HMAC CSRF、精确 HTTPS Owner Origin、JSON 大小及 schema、当前 main 提交 SHA 与公告文件 Git blob SHA。GitHub 写入只由服务端进行：独立 App 的短时 installation token 显式限定仓库 ID 1388968708、Contents write 与 Pull requests write；App 安装也只选此仓库，不选择 Workflows、Actions、Administration、Discussions 或其他权限，不启用任何 main 规则豁免。服务从未读取或回传身份 OAuth access token。

唯一目标是 CHNragdoll/anki-pipeline 的 `scripts/library/announcements.json`，以 main 的当前提交为基线，由服务器生成 `announcement-publish/<24 hex>` 的单文件候选分支；同样的基线和内容可复用已核对的候选。服务创建待审 PR，不会合并或直接改 main。现有 CI 对该前缀的 PR 强制仅允许该路径变化，并运行常规检查；[现有保护](BRANCH_PROTECTION.md) 不修改。仅在通过现有审查和 required checks 后，由维护者正常合并。若创建 PR 失败但候选已创建，界面提供固定比较链接用于恢复；不盲目重复提交。

合并触发既有 `Project metrics` 的 main `scripts/library/**` 路径构建，公告 SHA 随公开 `news.json` 输出；Owner 面板区分“发布申请”“主分支已更新／官网待构建”和“已同步”。不要以 PR 创建或 Worker 部署代替官网实际验证。

## Worker 发布变量（不要提交真实值）

保留现有 Worker 的 OWNER_AUTH_MODE、OWNER_ORIGIN、OWNER_GITHUB_ID、identity-only OAuth client 和 session key、OWNER_REPORTS 等值及绑定。新增：
- `ANNOUNCEMENTS_ENABLED=1` 和 `ANNOUNCEMENTS_CREATE_PR=1` 仅在独立 GitHub App 和 rollout 审查后启用；缺任一项、凭据或正确的 owner ID 一律拒绝写入。
- `ANNOUNCEMENTS_GITHUB_APP_ID`、`ANNOUNCEMENTS_GITHUB_INSTALLATION_ID`、`ANNOUNCEMENTS_GITHUB_PRIVATE_KEY`（Worker secrets；GitHub 原始 PKCS#1 RSA PEM 或 PKCS#8 PEM，两者均支持）。
- GitHub App 安装仅选本仓库（仓库 ID 1388968708）、Repository permissions: Contents Read & write、Pull requests Read & write、Metadata Read-only；不允许 Actions、Workflows、Administration 或其他仓库访问。关闭不必要 webhook、OAuth user token 流程；App 私钥始终保持服务端。不要复用现有 owner OAuth token 或统计 token。

参考 [GitHub short-lived installation token](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-an-installation-access-token-for-a-github-app)。回滚可先关闭 ANNOUNCEMENTS_ENABLED，再经正常 PR 恢复上一版本的公开配置或隐藏错误公告；现有私有统计、下载和反馈无需回滚。部署前先走合成测试，再在真实登录身份下只读核验，再单独授权一次实际发布。未启用凭据不应将写入测试替换成广权限令牌。
