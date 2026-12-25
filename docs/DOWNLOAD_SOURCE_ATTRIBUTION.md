# 下载入口归因

本统计回答“请求经哪个入口触发”，不回答“谁下载、是否传完”。官网、旧站、主 README 的带标记链接均跳转到**原来的 GitHub Release 附件**。GitHub 自己的附件计数不变。被转发的标记链接仍归原标签，不是对实际引荐网址的证明。未经过入口的直链没有来源，不能拿总下载减掉已归因数来还原历史。

| 入口 | 行为 |
| --- | --- |
| 官网 | 在 kaoyan.dad.ac.cn 上，将当前页附件链接换成 `/api/download-source/website?asset=…&page=…`，不发送单独的统计信标。 |
| 旧站 | 仅 chnragdoll.github.io/anki-pipeline/ 下的页面使用独立的 `legacy` 标签。两站各自保存偏好。 |
| 主 README | 受限的 `readme` 跳转；[每个附件的原始直链](DIRECT_DOWNLOADS.md) 不经过统计。 |
| 直接打开 Releases 或未标记链接 | 下载照常，不归因。 |

网站的第一方入口请求计数独立于 **GA4**。未选择 GA4、GA4 默认关闭、没有配置 GA ID，都不会阻止来源按钮工作。原有 GA4 对地区、Cookie 和统计模式的选择不变。页面显式说明统计项，并提供独立关闭选项。此前明确拒绝统计、DNT/GPC、无法读取偏好、嵌入页、关闭 JavaScript 和非官方镜像均使用原始直链。没有跨域 Cookie 或访客标识；旧站的偏好不能应用到 GitHub 的 Markdown 页面，README 可直接使用直链清单。Worker 不写 IP、UA、Referer、Cookie、设备标识或用户明细；平台基础设施日志须另行审查。

## 记录和报表

- 仅精确匹配当前项目目录的附件可计数。匿名 GET 记同一入口、文件、UTC 接收秒的次数，同一秒可大于一次。HEAD、DNT/GPC、已知预抓取/机器人和标记为子资源的请求不计。没有用指纹对重复下载去重，也不能保证识别所有机器人。
- 具体页面：只发送自有公开静态页面的规范目录路径（例如 `/math/`）。生成的真实 Sitemap 同时是 Worker 核对的路径白名单；不允许查询参数、Hash、任意外部网页地址、私有页面或用户标识进入页面维度。旧入口链接仅有来源时，页面未知，下载不受影响。相同秒、渠道及附件的不同页面请求分别合计，不是人均统计。
- 页面 URL 从固定源域名和验证过的路径重建。`tagged` 表示原始入口页面标记，不能证明复制链接的实际触发页；`matching-referrer` 表示浏览器提供的完整自有公开路径与标记一致（不保存原 header）；`readme-entry` 仅表示主 README 的入口标记，固定仓库首页 URL。所有选项均不采集身份或原始引荐 URL。浏览器仅传源站而不传完整路径时不会推断页面证据。
- 日总数（北京时间）、秒明细及可选页面子明细在一次 D1 事务内更新。旧表原样保留，升级前只有日期的记录不补造时间。日合计包含秒明细，绝不可相加。数据库不主动删除历史。
- `GET /api/download-source/report` 继续使用原有 bearer、固定地址、无缓存和严格 v1 日报字段。`?detail=1` 增加 UTC 秒明细，默认最近 30 个北京时间自然日；`?detail=1&day=YYYY-MM-DD` 可提取任一历史日。仅所有者授权读取。每次导出固定数据库已结束的写入秒（asOf）；采用稳定的复合游标翻页，不受后续写入影响。
- 新 `?detail=2` 和 `?detail=2&day=YYYY-MM-DD` 在原秒事件上附加可选 `pages:[{url,evidence,requests}]`。日、秒和原 v1 报告形状不变，每个页面子计数之和不超过其父秒计数；差额为该秒页面未知。旧流水不补造 URL，精确秒未有页面时仍保留原秒。原 `?detail=1` 兼容旧客户端，不包含页面字段。必要时缩小一页至完整父事件的边界（单页最多 4000 个页面子行），继续使用游标直到所有事件返回，不静默截断。
- 每页最多 500 个秒/渠道/附件组合，`eventsNext` 指向下一页的游标，不是总量上限。归档器检查所有页顺序、截止时刻及总量，并核对单个文件/渠道的已知时刻次数不超过其日合计；有错则不发布新快照。旧 Worker 返回的纯日报仍可读取。存入加密归档的完整报表移除游标，`eventsTruncated=false`。某个历史日可运行 `python3 scripts/archive_download_sources.py <私有输出文件> YYYY-MM-DD`，勿将明文或凭据提交到仓库。
- 文件以地域无关的固定 GitHub 前缀和受限路径跳转，不接受任意目标。D1 不可用、目录暂不可用或计数关闭，合法 302 仍给出原始 URL；若**整个跳转域名**不可达，应使用页面或 README 提供的原始直链清单。旧缓存页面的站内 POST 保留兼容，新页面只走一次跳转。

## 发布、验证和回滚

1. 在现有数据库执行 `deploy/kaoyan/download-sources.sql`（幂等建表，不删旧记录），核对原日表行数和请求数不变。只更新现有 kaoyan Worker 代码，保留域名、数据库、secret、现有 GA4 变量和开关。
2. 发布页面代码**之前**，用带 DNT 的 HEAD 核验 health 返回 200 与 `X-Download-Channel-Gateway: 3`；三个入口逐文件返回 302、Location 与原始 GitHub 地址相同。无授权的 report 必须是 401。线上验收不制造下载。
3. 核对所有者数据流程能接受新字段后发布生成器、脚本和归档器。启用的页面带 `data-source-tracking="1"`；不启用则原链接不动。README 旧标记继续可用，`scripts/download_sources.py activate` 可在核验后刷新直链目录。对线上页面只验证真实 href 与无计数请求；和之后的自然请求核对私有报表。
4. 本地运行 Node 22.13+ `node --test tests/test_download_sources.cjs tests/test_download_analytics.cjs tests/test_ga4_worker.cjs`、`python3 -m unittest tests.test_download_sources tests.test_project_download_slots tests.test_library`。按原方法生成页面，运行 `node tests/download_channel_browser.cjs <生成的站点目录>`（需要 playwright-core 和 Chromium；可用 PLAYWRIGHT_CORE_PATH 与 CHROMIUM_PATH 指定），浏览器和线上网络隔离。
5. 回滚优先关闭计数、恢复原始 href 并重建 Pages；生成器失效时也能点直链清单。**保留仍兼容三个入口的跳转**，不要直接退回不识别网站标签的旧 Worker，使缓存链接失效。保留全部三个表和原有私有加密归档。统计中断不等于零请求。

## 私有对账中的 Unknown

`Unknown` 只是一项差额估算，不是第四个已观测来源。采集器从同一次作业刚生成的私有原始 GitHub 历史中取相邻的两个实际采样，按同一个不可变 GitHub 附件 ID 对比原始累计计数。口径沿用「下载」图：PDF、APKG 以及已登记的学习资料 ZIP，不包含校验文件等元数据。对于每个可比附件、同一时间窗，计算 **GitHub 附件增量 − 这三个带标签入口的请求数**。两个系统的计数定义、观测时刻和处理延迟不同，这不是实际的第四渠道，不代表精确的未知人数或下载完成数；不应加入三个已观察入口的百分比分母，也没有逐点击文件/时间事件。

- 独立变量 `DOWNLOAD_CHANNEL_COVERAGE_SINCE` 由维护者在三个入口已确认上线后设置为真实 UTC 截止时刻（ISO 8601）；绝不使用首条点击或早于上线的猜测。变量缺失时仍保留全部直接归因数据，但不生成估算。若发生停采、回退，须清除或重新设定可信起点。
- 不跨不同资产 ID 弥补基数；附件被换版/更名、无前后可比样本、计数倒退、已归因请求超过 GitHub 增量、相同时钟秒落在边界无法排序、历史按日数据无法拆分时，对应结果为「不可估」，不是 0。数据缺口只能以已覆盖时间窗为准，不能外推。晚写入的自然请求可能修正下一份估算。
- 私有输出 `reconciliation` 同时提供准确比较窗口、附件字典、实际原始增量、可对齐的渠道计数和状态。只有 `status=estimated` 才有数值 `unknown`，其他情况使用 null。未标注的学科或年份不猜测。该对象只供私有归档、本人 App 和本人网页使用，不写 D1 渠道表或任何公开页面。

- 为不丢失老版附件的可比零记录，窗口可带 `zeroAssetIds`：每个列出的 ID 均已单独核实该窗 rawDelta、tracked、unknown 全部为 0。未列出的 ID 不能默认为 0。与 rows 中各 ID 必须互斥；所有确切事件、非零和不可比较行均不靠此简写。
