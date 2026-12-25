# 项目数据（本人私有统计）

维护者入口：[项目数据（需要本人 GitHub 登录）](https://chnragdoll.github.io/anki-pipeline/analystic/)。

公开资料首页、Release 附件、原始备用直链及附件下载次数维持公开。详细流量、来源、Star/Fork 时间及净增、趋势和采样历史仅维护者本人访问。Web 使用专用经过身份核验的站点，原生 Star App 使用既有授权加密归档；不在网页、公共资源或公开Git中写新明文统计。旧历史提交或第三方曾保存的公开数据不可追溯撤回。

维护和恢复以[私有统计操作手册](../deploy/owner-dashboard/README.md)为准。以下保留旧发布背景与统计口径，其中有关原明文数据分支、公开 JSON、公开互动统计页的表述属于切换前历史方案，不得据此恢复公开统计发布。

---

# 首页项目数据

`scripts/project_metrics.py` 从当前 README 下载表读取五本书的正式 APKG、卡数与有卡分组。新增书籍或更新下载表后，概览随下次采集更新，无需另写一份数量。

## 口径

- 标题的 APKG 下载：所有公开 Release 中 `.apkg` 附件的下载次数之和，包含历史版本；排除校验、JSON、补丁等附件。是下载次数，不是用户人数。
- 下载表中的单书下载：该固定发行页下所有 APKG 附件累计下载；概览同时列出“当前包下载”（表中链接的那一个 APKG）和“全部版本下载”（固定发行页所有 APKG）。两者明确区分。
- 16,807 张卡是五个完整包的卡数合计，包含说明／查阅卡；跨年份和跨书可能重复，不是去重知识点数。
- 1,631 道试题只统计政治和408，不把英语例句当独立试题相加。
- PV、每日 UV、Clone 和每日独立克隆者来自 GitHub Traffic，按 GitHub 的 UTC 日界展示；不能把每日 UV 相加作为区间独立访客。
- 接口返回日期覆盖旧记录，包括下修；未返回的日期不补零。当天数据可能未完整。图中单独标出数据截止日与采集时间，GitHub 有延迟时不伪造最近日期。
- 每次成功采集的完整统计快照保存在 `project-metrics` 分支的 `runs/<运行编号>/<尝试次数>/snapshot.json`。根目录的 `snapshot.json` 供统计页读取最新结果，`history.json` 供后续采集延续历史。快照保留各项统计指标、累计历史、本次读取的 Traffic 数据及读取状态。
- README 的静态 Star 图按当前仍保留 Star 的时间重建。交互页使用归档的每日实际 Star 总量。
- 活动面板按当前仓库显示 Star、Fork、开放 Issue＋PR、近30天提交与 GitHub 语言字节比例；语言比例不是卡包资料占比。这里用同一生成器实现 Metrics 类项目面板，避免再接入一套个人统计服务和额外令牌。

## 下载历史

每次成功采集都会保存时间、PDF 与 Anki 总量、各发行页总量，以及所有公开附件的 GitHub ID 和下载次数。已下架的附件仍可按 ID 回查。同名替换会产生新 ID。GitHub 提供的是累计下载次数。

历史从数据分支的 `snapshot.json` 提交及主分支保存的两份早期快照回补，保留采样时间、来源提交、当时公布的发行页总量和已记录的文件计数。旧快照缺少附件 ID 时按当时的发行标签和文件名展示。2026 年 11 月 13 日四份答题卡换版前的计数来自发布操作保存的 GitHub Release 响应。

下载折线按北京时间取每日最后一次采样，趋势线使用有值日期做最小二乘拟合。每日变化量取相邻自然日最后两笔采样的差，缺采日期留空。下架和同名替换会影响公开附件总量。下载速度 K 线将间隔在 24 小时内的相邻采样差折算为次／天，按北京时间归入后一笔采样的日期。橙线和蓝线分别是 3 日和 7 日收盘速度的移动平均。Star 折线与每日变化使用已采集的 UTC 日总数。

交互页的「趋势建模」按 30 天、90 天或全部记录，分别对每日 PV、每日 UV、公开 PDF＋Anki 累计下载和累计 Star 做最小二乘拟合。每项使用自己的日界和可用历史，按实际日期间隔计算，跳过缺采日期。流量拟合排除最近一次流量采集所在的 UTC 日及以后。图中显示斜率、实测天数和 R²，至少需要两个观测日期。实测值恒定时 R² 不适用。累计下载的斜率会受到公开附件换版影响。

项目总览使用同一 UTC 时间范围展示仓库访问、PDF 与 Anki 下载净变化、克隆、Star 净增和默认分支提交。总量按有记录的日期汇总，独立人数显示每日平均值，图例注明有记录天数。下载和 Star 使用相邻两日末次采样的差。提交仅在已知覆盖区间内以零表示无提交。每日对照表保留缺采值，关联表仅对至少五个同日配对样本计算 Pearson 相关系数。来源、内容规模、发行页、下载栏目和 Star 综合模型均可从总览进入。Star 综合模型随总览日期范围更新，以北京时间为日界，并显示标准化输入的回归方程。

「浏览、访客与下载对 Star 的综合模型」使用已结束的北京时间日期。GitHub PV 和 UV 保留 UTC 日界，按同一日期与北京时间的下载和 Star 数据配对。每日 PV、UV 与同日下载净变化是输入，Star 净增是目标。下载和 Star 使用相邻自然日最后一次采样的差，缺任一项的日期不纳入。岭回归先按训练集标准化输入，对系数使用单位 L2 惩罚，截距不惩罚。表中系数表示其余指标固定时，单项增加一个标准差对应的模型变化。滚动验证先用最早五个完整日期训练，再逐日用此前数据拟合并比较历史均值基准的绝对误差。验证使用目标日已观测到的三个输入。结果表示样本内统计关联，附件换版可能影响下载净变化。

每日 Star 预测使用此前 30 个北京时间日期内的完整样本，至少需要 5 天。以最近 3 个完整样本的平均 PV、UV 和下载净变化估计当日输入，每日首次成功生成的预测写入历史，后续采集保留原值。橙色预测线显示今日预测。昨日拟合值尚未算出时，橙线也显示昨日原预测。拟合值可用后，昨日切换至青色拟合线，原预测仍可从历史 JSON 查阅。当天实测净增以最近一次采集和前一日末次采集之差计算。跨日后，前一日末次采集形成最终记录，缺少相邻两日采集时留空。北京时间 Star 历史从数据分支的快照回补，种子记录采集时间和来源提交。

统计工作流在每小时计划任务、手动运行和 Release 发布、编辑、取消发布或删除时采集。替换或删除附件前，先手动运行一次统计工作流，等数据分支保存该批附件的最后一次计数再操作。附件上传和删除本身没有独立的 Release 工作流触发事件。

## 下载栏目与维护中的发行页

下载栏目用稳定的资料身份统计，例如「数学一 · 真题试卷 PDF」和「数学一 · A4 动态留白做题本」。更新文件名或上传新版本后，已识别的旧附件和新附件仍计入同一栏目。同一附件在主页和专题页出现多次时只计一次。点开栏目可按附件 ID 查看每个版本的计数和每日记录。仍在发行页的旧版保留独立记录。GitHub 的附件计数覆盖直接下载和所有使用该链接的页面，无法按入口归因。

下架的附件保留最后一次可核验的计数。旧快照缺少附件 ID、无法确定版本归属时，按可核验记录展示；从未保存的下载无法回补。日增取所选时区相邻自然日末次采样之差，缺采留空，当前日期只统计至最近采集。下载趋势页的「维护中的发行页」按维护标签选择，不再把各版附件放进选择列表。原始历史仍在数据分支的 `history.json`。

## 统一时区

网页页首和本地「Star 记录」窗口各有一个时区入口，默认北京时间，可选 UTC。切换会更新 Star 趋势和下载数据的日界，本地增减记录与名单时间也随窗口设置切换。GitHub Traffic 和仓库维护热力图保留来源的 UTC 日汇总。存档预测和本地净增核对保留原来的北京时间基线，并在界面标出。

## 可交互统计与维护热力图

README 通过 `img/picture` 嵌入 SVG，不能运行脚本或保证图片内部的逐点悬停提示。因此静态图直接标注数据点数值；活动面板默认折叠。

同一快照还生成 `index.html` 自包含交互页，无第三方 CDN、无需令牌、可离线打开。访客、克隆、Star 和维护热力图支持悬停提示、点击固定、再次点击／Esc取消、键盘焦点及方向键查看，手机可点按；支持时间范围切换和逐日明细表。数据只在本地 DOM 解析，不发送到其他服务。

维护热力图来自 GitHub 默认分支近366天的提交，按提交者日期（UTC）归档，不是所有仓库贡献，也不是推送次数。包含合并提交，尚未合并的本地维护分支不计入。未获本次采集数据的旧快照不应显示一整年零活动。

本地交互入口：`http://127.0.0.1:8771/readme-project-metrics/assets/project-metrics/index.html`；局域网入口将主机替换为电脑 IP。GitHub 内直接打开 HTML 文件只会查看源码；要供公众交互使用，发布时需将数据分支的 `index.html` 部署为静态网站（如 GitHub Pages），并在验证实际地址后更新 README 链接。不能声称 README 图片本身可运行脚本。

## 更新与权限

工作流 `.github/workflows/project-metrics.yml` 每小时第23分钟（GitHub 调度可能延迟）、修改相关 main 文件后、或手动触发时运行。先取数据分支的归档，再采集并只向该数据分支提交。常规 `GITHUB_TOKEN` 负责写该分支，main 仍遵守 PR 和逐次合并确认。

当前本地 README 使用仓库内真实快照的相对路径，编辑器和离线预览都可直接显示，不提前引用尚不存在的远端图片。获准发布后，先初始化并验证数据分支，再执行 `python3 scripts/project_metrics.py --activate-remote-links`，将 README 切换至该分支的实时 SVG。该命令会匿名验证全部图片和快照，任何一个失败都不修改 README；随后按正常 PR 流程发布这次链接切换。切换前只能称快照预览，不能称每日自动展示已启用。

GitHub Traffic 接口需要额外的仓库 Administration 读取权限，普通 Actions `GITHUB_TOKEN` 通常不足。配置仓库 Secret **`PROJECT_METRICS_TOKEN`**：使用仅选择本仓库的细粒度令牌，权限 **Administration: read、Contents: read**（Metadata: read 自动附带）。不要把个人 `gh auth token` 的宽权限令牌复制到这里。该令牌只读；数据分支写入继续使用短期 `GITHUB_TOKEN`。

缺少专用 Secret 时，公开数据仍更新，Traffic 保留最近一次真实数据并标注本次不可读取，Actions 发出警告，不将失败值写成零。令牌撤销或过期时同样处理。GitHub 仅提供滚动14天 Traffic，漏采超过窗口的历史无法回补。

本地首轮使用电脑已有的 gh 授权读取官方数据，不创建或导出新凭据。**本次交付是本地预览；工作流合并到 main 且配置专用 Secret 后，远端每小时采集才会生效。**

## 本地复现

```sh
python3 scripts/project_metrics.py
python3 scripts/project_metrics.py --snapshot assets/project-metrics/snapshot.json --output output/metrics-offline
python3 -m unittest tests.test_project_metrics -v
# 可选浏览器回归（本地安装 puppeteer-core 后）
PUPPETEER_CORE_PATH=/path/to/node_modules/puppeteer-core node scripts/verify_project_metrics_browser.cjs
```

`assets/project-metrics/` 是随代码保留的真实首轮快照和离线预览兜底。自动更新以数据分支为准。脚本只使用 Python 标准库与 GitHub CLI；不读学习记录、PostgreSQL 或个人集合，也不修改卡包。

## 回退

禁用 Project metrics 工作流即可停止自动采集；将 README 图片链接改回 `assets/project-metrics/*.svg` 可使用随代码保存的快照。归档和源码均保留；不要为一次采集失败删除数据分支。

概览使用“考研408历年真题”和“考研政治历年真题”完整名称。交互页的每个卡包名称链接到其固定 Release 页；README 图片下另有对应文本链接，避免依赖图片内部链接。当前访客与克隆逐日存档覆盖 2026-10-18—2026-10-31；持续自动采集需先发布并启用工作流，未采集的早期日期不能补回。

交互页“刷新数据”通过 no-store 请求读取最新 snapshot；有新快照时重新载入页面，无新数据时明确显示原采集时间。按钮不携带令牌、不伪装为实时 GitHub 采集；需要立刻重新采集时，使用旁边的 GitHub Actions 入口手动触发工作流。README 概览使用原生表格，卡包名称及下载徽章均链接对应固定 Release，仓库活动默认折叠。

## 本次发布配置

公开交互入口为 https://chnragdoll.github.io/anki-pipeline/ 。工作流将同一次采集的自包含页面、SVG 和公开 JSON 上传为 Pages artifact 并部署，使用固定提交的官方 Pages actions；不会上传项目目录、学习数据或凭据。仓库 Pages 使用 GitHub Actions 构建方式。合并本 PR 后触发首轮采集与部署；只有部署完成并实测公开 URL 后才算自动更新已上线。README 图片使用已验证的 project-metrics 数据分支，交互页使用 Pages；本机相对快照继续保留作离线兜底。

## 私密官网边缘统计（Cloudflare）

`Star 记录` 的「官网访问」默认展示 Cloudflare 标签；GA4 访问与下载、Google Search Console 是独立标签。Cloudflare 从边缘服务端记录自定义域名 `kaoyan.dad.ac.cn` / `yanxishi.dad.ac.cn` 的按 UTC 日期聚合次数，无需访客前端 GA4 埋点。HTTP 请求包括静态文件和自动流量；PV 是成功的 2xx HTML 响应；Visits 是 Cloudflare 定义的外站或直接来源访问，不是 UV。三者均可能含爬虫，来源支持自适应采样，估计值会随时间修订。旧 GitHub Pages 直访和研习室离线操作不在此口径，下载量仍以 GitHub Release API 为准。

配置 `github-pages` Actions 环境（也可用仓库级）的 Secret `CLOUDFLARE_ANALYTICS_TOKEN`，使用 Cloudflare API Token 仅授予 `dad.ac.cn` zone 的 **Zone → Analytics → Read** 权限。另设 Actions Variable `CLOUDFLARE_ANALYTICS_ZONE_ID` 为控制台展示的该区 ID。已有 `STAR_ROSTER_PASSPHRASE` 不需改动。禁止向 README、Pages、公有 JSON、日志、代码、聊天传输 token 或明文边缘数据。成功时只上传 AES256/GPG 密文 `latest-cloudflare.json.gpg` 与 `runs/<run>/<attempt>/cloudflare.json.gpg` 至数据分支；原文临时文件只使用保护的 runner 临时目录并清除。客户端使用已有本机 GPG 名单解密文件在内存解密；token 不进入客户端。

Cloudflare 提供约 31 日滚动窗口，收集器每次回查最近 30 个 UTC 日期并用真实返回的记录覆盖已有日期，保留既有更早历史；缺采不补零。若凭据缺失、API 错误、无可核查记录或无法解密/加密，不替换最新成功归档，其余统计与部署继续。客户端展示最近成功采集时间、覆盖天数及缺失值；不合并 GA4 或独立访客。90 天范围仅显示已归档的日数。免费方案无新增服务器、数据库或付费日志；GraphQL 查询官方文档：https://developers.cloudflare.com/analytics/graphql-api/ 。

### 独立访客 UV（与 Visits 不同）

只读取官方 GraphQL `httpRequests1dGroups.uniq.uniques` 的完整 UTC 日聚合，含可能的自动流量，不请求或存储原始 IP、UA 或其他用户标识。尝试按 hostname 过滤且按 hostname 维度验证；不支持时仅显示全 zone `dad.ac.cn` 日 UV，明确不属于单站，并允许其它站点流量计入。日 UV 为不同 IP 估算，跨日可能重复，同一 NAT IP 可能合并多个人，因此不代表人数，不提供相加伪造的多日区间 UV。保持旧密文兼容；新增可选 `uv_days`、`uv_status` 字段，按 scope/date 保存成功记录，失败保留原有效历史及基础三项。官方聚合说明：https://developers.cloudflare.com/analytics/graphql-api/features/data-sets/ 。

### 访客仪表盘

在既有加密 Cloudflare 报表新增可选 `detail_sets`、`hourly` 与 `hourly_status` 字段。按主机与 24 小时、7/28/30 日范围，直接请求官方 GraphQL 低基数聚合，依据实际权限显示国家、设备、浏览器家族、OS 家族、来源主机、公开路径、HTTP 状态码与已验证爬虫类别。不读取 IP、完整 UA、URL query、会话标识，不请求新权限。来源名称只保留已知公共域名，其他来源归并；路径只请求允许的公开静态路由，由服务端过滤，白名单来自公开 sitemap 以及已知公共入口（当前 195 路由（含研习室公开入口 /yanxishi/app/，不含其 data 子路径））。排名用独立区间聚合而非相加每日 Top N；查询返回达到上限时注明截断。浏览分布按成功 2xx HTML 的 count / visits，状态码和爬虫类别按所有 eyeball HTTP 请求；未验证爬虫不等于已验证真人。各面板独立失败时保留上一份可用数据并注明时间，未返回不填零。每日趋势保留既有历史；90 日分布因免费 API 回溯限制不呈现。

24 小时定义为截至采集时间的前 24 小时（UTC，首尾小时可能未满），GraphQL 按 `datetimeHour` 真实取样。曲线可切换 PV / Visits / Requests、两站对照、悬停查看、点击固定、拖拽框选缩放、重置；主机对照、排名、筛选与排序独立支持。国家分布采用离线静态 Natural Earth 1:110m v5.1.2 数据（公有领域：https://www.naturalearthdata.com/about/terms-of-use/ ，源码 https://github.com/nvkelso/natural-earth-vector/tree/v5.1.2/geojson ），仅使用简化陆地填充及国家标签坐标，无政治边界线，不传输统计到地图服务。

生产每次约 45–50 条附加查询、4 线程并发，低于公开 300/5min 查询限制；失败不影响基础统计。实际权限由生产只读 API 返回决定；付费或不可用维度保持不可用，不启用额外跟踪。

访客趋势的 PV / Visits / Requests / UV 在同一原生图表多选显示；悬停的数据点旁显示同站同点的三个指标，两站对照会同时显示两站；点击固定、拖动缩放与重置。UV 仅显示全域完整 UTC 日估算而非子域；24h 图不显示 UV 曲线，明细表另列近7个完整 UTC 日的全域 UV。统一明细表列出主机、日期/小时和 PV/Visits/Requests/UV，分站 UV 不可用用短横线，全域 UV 独立行。页面跟随顶栏统计时区：北京时间显示 UTC 日桶的实际 08:00–次日08:00 边界，不把 UTC 聚合伪装成本地00:00日总数；小时、采集时间、分布区间均转换显示而原档保持UTC。

### 本机手动实时刷新（可选）
在 macOS Star 记录「项目数据 → 官网访问 → Cloudflare 流量 → 齿轮：本地实时配置」填写仅 dad.ac.cn 的单独 Zone Analytics:Read token 与 Zone ID。令牌只存 macOS 非同步系统钥匙串（服务 `local.anki-pipeline.star-roster.cloudflare`，账号 `zone-analytics-read`），Zone ID 保存为本机设置。已保存令牌不回显，可移除本机配置，GitHub Actions Secret 与已有加密归档不改变。没有本机配置时原刷新按钮仍读取 GitHub 加密归档。

配置后点击本页刷新，应用以同一内置 Python collector 直连官方 GraphQL；token 与已有私密聚合通过单次受控 stdin pipe 在本机进程间传递，不进命令行参数、环境变量、日志或文件。只读取现有过滤字段，刷新所选时间窗口的分布和基础近30日聚合；其他窗口历史显示采集时间和未刷新状态。新聚合保留在进程内存中，不公开、不覆盖 GitHub 历史。直连成功显示最近成功采集时间及「本地直连 Cloudflare」，失败保存最后成功数据，随时可选「读取云归档」。30s限频、防重入和180s进程超时，不触发 Actions，不开新服务器。Cloudflare 数据本身可能有采样和延迟，不代表即时逐条请求。

### 同图多指标归一化与 Ragdoll Workflow 连线

默认同时显示 PV（蓝）、Visits（绿）、Requests（橙），按图例多选隐藏/显示；完整日范围可选全域 UV（紫），不是当前子域且小时视图禁用 UV。各序列以当前完整所选时间范围的真实峰值为 100%，0 为 0%，峰值为0时显示0%；不是 min-max，绝对值见图例峰值与同点 tooltip。双站独立归一化，当前站实线、对照站虚线。拖拽缩放不改变归一化基准；横轴按所选时区（默认北京时间）展示实际时间桶，以已选指标的真实首末桶为边界，未选择的 UV 不会将横轴拉长；内部缺失数据保留空档且断线，不补零。

曲线采用横向单调的 0.35 平滑图形插值，与 Ragdoll Workflow 的绘图风格一致，而非回归或移动平均。依据 ECharts 6.1.0 `src/chart/line/poly.ts` monotone-x 三次 Bézier：每对相邻采样 A、B 的中间水平切线控制点为 `(Ax+0.35Δx,Ay)`、`(Bx−0.35Δx,By)`，段的首尾控制点收拢至端点。连线始终通过实测点、不产生区间 y 过冲；tooltip 从真实数据读取，不将曲线中间值当成数据。缩放区间绘制裁剪至图框。

24 小时图默认隐藏样本圆点，只在悬停或固定时显示该真实时间桶的数据点；日图保留样本点。缓存按报表、时间粒度和时区更新，预先计算桶索引、时间标签、各序列峰值、真实值索引与曲线路径；指标选择仅过滤现成序列，缩放变换曲线路径，鼠标跨越实际时间桶时才无动画更新悬停层。
