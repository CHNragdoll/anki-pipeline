# Star 记录（macOS）

用于查看 anki-pipeline 的项目数据、Star 增减与名单、Fork 记录，以及本地提交图和文件差异。公开统计来自 [GitHub Pages](https://chnragdoll.github.io/anki-pipeline/analystic/)，Git 记录读取本地检出。

## 构建和打开

App 最低支持 macOS 14。构建需要 macOS 15 SDK 或更新版本（Xcode 16 或对应版本的 Xcode Command Line Tools）。从 anki-pipeline 仓库根目录运行：

```sh
bash apps/star-roster/build.sh
open 'apps/star-roster/Star 记录.app'
```

脚本以当前 Mac 的架构构建并使用临时签名，默认输出到源码目录。也可将自定义 `.app` 路径作为第一个参数。

若需随 App 提供离线下载栏目，可用 `STAR_METRICS_PREVIEW_HTML` 指向通过 `scripts/project_metrics.py --snapshot …` 生成的 `index.html` 后构建。App 启动时先显示带原始采集时间的最新本机真实快照（内置或此前已成功渲染并保存的公开统计），在线更新在后台完成，不因大文件下载而隐藏现有图表；没有任何快照时显示明确的加载/错误提示。仅缓存完整、已成功渲染的公开统计 HTML，不缓存加密名单或所有者报表。

## 配置 Git 记录

从默认构建位置打开时，App 自动使用该 checkout。若移动了 `.app` 或使用了自定义构建路径，在本地 anki-pipeline 仓库根目录运行以下命令，再重启 App：

```sh
defaults write local.anki-pipeline.star-roster repositoryPath -string "$(pwd -P)"
```

Git 记录的「刷新」从检出的 `origin` 更新远端跟踪分支，然后重读历史。可以查看提交和工作区文件差异。

## 项目数据与加密归档

项目数据中的公开统计和当前 Fork 列表可直接查看。「下载栏目」查看各科目、资料类型或做题本版式的跨版本累计和每日变化。窗口页首的时区入口作用于增减记录、当前名单和项目数据中可以换日界的图表。GitHub API 达到匿名速率限制时，部分查询可使用已登录的 GitHub CLI（`gh`）。

Star 名单及加密的 Fork 快照需要 GPG 和维护者已有的解密文件 `~/.local/share/anki-pipeline/star-roster/passphrase`。解密在本机完成，文件应保留在仓库外。具备访问权限时，可用以下命令检查 Star 归档读取：

```sh
'apps/star-roster/Star 记录.app/Contents/MacOS/StarRoster' --verify
```

## 本地分析与自动采集

「项目数据」按分析、流量与下载、Star 与仓库分为三组 13 个模块。运营图谱含六组 47 个图表；模型页提供 Star 日内、今日下载及未来 7 天预测（可选择下载栏目）。预测模块与图谱使用 App 内置的 JavaScript 资源，缺采日不填零。

「自动采集」可选择 **关闭 / 每小时整点 / 每半小时**，固定北京时间 :00 或 :00/:30，与图表显示时区无关。升级时保留原整点开关（原关闭仍关闭，原开启仍整点）。首次打开新版会登记当前 macOS 登录用户的 LaunchAgent；退出 App 或关闭窗口后仍可采集。睡眠时不承诺整点执行，唤醒后只核对并补当前时间槽，不补造已错过的历史；关机或注销时不会采集。GitHub 原 :23 定时任务仍独立运行不变。

后台 helper 与「立即采集」共享本机跨进程锁和持久时间槽记录。每次先核对 GitHub 当前槽的手动运行（不把远端 schedule 当作手动运行）；已接受、尚未返回运行 ID 或结果不明确均只核对、不重复提交。明确拒绝可在当前槽内稍后重新核对再重试。关闭会停止自动提交、卸载自己的 LaunchAgent，手动入口仍可用。用户明确点「立即采集」时，先查 Main 分支最新手动运行及其准确运行状态：只有上一轮已明确完成才允许再次主动提交；正在执行／排队／未知状态或本机已接受的运行尚未在最新列表出现时只核对或等待，不重复提交。手动运行覆盖其实际所在槽的自动采集；跨槽仍在执行或手动提交结果未确认时，下一槽先核对等待，结束且新槽为空才按原自动规则触发。自动仍每槽最多一次，旧自动未知请求跨槽不回填，紧邻跨槽先保守核对。已送达 GitHub 的请求不会被取消；独立 GitHub cron 等其它外部触发不属于本机手动槽。

后台状态与最近核对时间显示在项目数据页；日志面板含独立、限长的后台日志。用户级任务名 `local.anki-pipeline.star-roster.metrics-scheduler`，设置与运行记录位于 `~/Library/Application Support/Star Roster/MetricsScheduler`。诊断可使用 `launchctl print gui/$(id -u)/local.anki-pipeline.star-roster.metrics-scheduler` 或 Console 的 `local.anki-pipeline.star-roster` / `Metrics scheduler`。后台继续使用本机已登录 GitHub CLI（gh），不读取或写入任何 token；未登录、网络不可用时会记录并等待下次核对。升级前应退出旧版 App 并保留已签名旧应用备份，避免旧版进程与新 helper 并行（旧版不遵循新共享锁）。若旧版仅记录了已提交小时、不能确定具体分钟，迁移期前半槽仍受保护；若切换半小时，后半槽先核对当前槽及旧整小时最新 GitHub 手动运行的实际创建时间，只有确证最新运行在前半槽且当前半槽为空才独立采集。若运行在当前半槽则登记已有运行，查询失败或暂无可信证据仍保守不重发，界面明确显示迁移保护。下一小时按新设置正常运行。“已接受”仅指 GitHub 收到请求，不表示工作流最终采集或部署成功；最终结论通过 App 运行记录查看。回退旧版前，先在新版选择关闭以卸载其后台任务，再退出新版并恢复旧应用备份。

开发回归（只用 fake gh 与合成北京时间，不访问真实远端）：

```sh
python3 tests/test_star_metrics_scheduler.py -v
# 仅在测试用户会话，额外用唯一临时 label 实测 launchd；测试后卸载。
STAR_METRICS_TEST_LAUNCHD=1 python3 tests/test_star_metrics_scheduler.py -v
```


「Git 记录」的工作区检查独立于提交历史，固定使用当前配置的本地检出，不自动切换分支或仓库。检查前逐条读取 Git 索引并仅查询跟踪路径及其父目录的文件元数据，识别所有 iCloud / File Provider 云端占位，不只检查根 `.gitignore`。

- 完全可安全核查的本地工作区仍使用真实 Git 状态，显示已暂存／未暂存／未跟踪及完整差异。全量检查有有限时间门；失败或超时保留可核实的部分信息，不影响提交历史。
- 发现云端占位、无法读取的 Git 元数据／路径／忽略规则等风险时，不打开工作树正文、不运行工作树 Git 状态或差异、不调用内容过滤器、不强制下载，也不修改 Git 索引。显示云端占位个数、已暂存的索引/HEAD 精确差异、能够由元数据确证的删除、大小/时间/执行位等变化的「元数据候选」（并不等同于 Git 已确认修改）。完全相同对象且唯一对应的暂存重命名会显示路径；其他可能的重命名仅列为真实新增/删除。
- 其余物化文件正文及未跟踪／忽略规则未经完整核验，明确显示「部分核查」，零已确认变化不是干净。部分状态仅可看路径，不打开差异预览；不主动下载用户云文件。全量检查尝试后若失败，明确显示全量未完成，而不声称从未读取内容。
- 开发诊断可运行本机已构建App的 `--git-worktree-audit <仓库绝对路径>`。它固定只做 Git 索引／HEAD树／metadata审计；即使仓库完全物化也不执行全量状态，输出摘要及实际命令记录。真实App fixture测试使用临时自建Git仓库，无网络、无生产状态，测试索引SHA不变。

「官网访问 → Cloudflare 流量」默认近 24 小时；GA4 和 Google 搜索独立默认近 28 天，切换报表不会重置用户选择的 Cloudflare 范围。

## 搜索与下载

「项目数据 → 官网访问 → Google 搜索」可按考研资料库或研习室查看近 7、28、90 天的关键词、展示量、点击量、点击率与平均排名。资料库默认显示 GitHub Pages，可切换至 kaoyan.dad.ac.cn。各网址前缀独立查询，不相加。只需 Search Console 读取权限，无需 GA4 属性 ID。数据按太平洋时间统计至昨天，仅使用 Google 已确定的数据。总数来自站点汇总，可能含未公开的搜索词。

「项目数据 → 搜索与下载」可以按日期、Pages 落地页和下载栏目查看 GitHub 流量、Search Console、GA4 按钮点击及 Release 附件下载。下载栏目的增量沿用已有版本归档。各数据源沿用自己的报告日界，按钮点击和 Release 下载分别展示。

1. 在 Google Cloud 项目中启用 Google Search Console API 和 Google Analytics Data API，创建桌面应用 OAuth 客户端。首次配置时为 OAuth 应用设置受众。若使用测试模式，把有 Search Console 和 GA4 读取权限的 Google 账号加到测试用户中。
2. 在 App 点击「连接 Google」，选择桌面客户端 JSON，并在系统浏览器中授予只读权限。本机凭据保存在当前用户的 Application Support 目录，文件权限为 `0600`。在 Google 账号的第三方连接页面可撤销授权。
3. 在 GA4 为 Pages 创建 Web 数据流。把数据流的 Measurement ID 配为仓库 Actions 变量 `GA4_MEASUREMENT_ID`，将数字 Property ID 填入 App。
4. 在 GA4 创建事件范围的自定义维度，事件参数填写 `download_slot`。Pages 部署时识别 README 中的固定下载栏目，访客开启页面底部的访问与点击统计后，在相关链接点击时发送 `release_download_click`。缺少 Measurement ID 或访客未开启统计时，页面不会加载 Google Analytics 标签。
5. 部署后使用 GA4 DebugView 核对点击事件，待 GA4 报表处理完成再在 App 中读取。Search Console 可读取已有搜索历史，GA4 点击从标签启用后开始积累。

Google 报表和 OAuth 授权信息仅由本地 App 使用。公开 Pages 包含启用点击采集所需的公开 Measurement ID。

### 本地结构化导出

在窗口右上角选择「导出」，设置包含首尾两天的日期范围，勾选要导出的数据类别，再用系统保存面板选择文件名和位置。日级报表沿用各来源自己的时区，采集快照使用窗口选定的时区筛选。导出读取日期范围内可取得的历史，独立于图表范围、当前页面和分页显示。来源不可用或读取不完整时，文件中的每个数据集都有状态和问题清单。

- JSON 使用带版本的 UTF-8 结构，包含数据类别、日期口径、来源状态和明细。
- CSV 用 JSON Pointer 标识字段，用 JSON 标量表示值，保留嵌套对象、数组、空值和数字类型。
- Markdown 附有同样完整的 JSON。

名单明细取自本机已授权解密的归档，包含 GitHub 用户名与采样时间。Google 报表取自已连接的只读来源。导出文件只写入选择的本机位置，OAuth 凭据和 GPG 密钥不进入报表。

## 官网访问

在「项目数据 → 官网访问」切换考研资料库和研习室官网。两站使用同一 GA4 属性，按域名和路径区分，分别征求同意。旧版点击授权不会自动启用浏览统计。选择近 7、28 或 90 天可查看浏览量、区间访客数、下载点击、域名、热门页面和会话来源。报表包含今天，以 GA4 属性时区为准。

每次同意的页面加载发送一次 `site_page_view`。本次加载的首次下载点击发送 `site_download_page`，每次点击发送 `release_download_click`。点击率为发生下载点击的浏览次数除以浏览量。点击不代表下载完成。授权失效时请在「搜索与下载」重新连接 Google。

### 所有者统计迁移（双写验证门槛）

App 先验证 GitHub Actions 所有者密文工件的指针、SHA256、固定三个文件、GPG 及同批采集时间；同一账号已登录的本机 gh 与已有 GPG 密钥足够，不需要另存云端 token。真实发布工件验证成功且指针含已验证真实 owner 登录门禁的合法 dashboardURL 后，本机才启用只读所有者模式（rehearsal 无该地址，不激活），未来请求不会回退旧公开统计 JSON / HTML；未启用或未获数据时不显示零数。只有最新已验证的**加密** ZIP 在本机私有目录缓存，仍会显示采集时间。旧公开历史若此前已缓存在 Mac 可继续使用，未迁移也未缓存的条目标注缺失，不会公开下载补齐。所有者网页链接只接受已验证指针内 HTTPS 单一允许域名，未准备时显示明确提示。对外构建不得包含真实私有快照。上线前必须在真实 App 验证加密最新统计、下载/Star/流量图、历史和导出。

可在启用保护模式前使用本机构建的 StarRoster --owner-bundle-audit <pointer.json> <artifact.zip> 审计 GitHub Actions rehearsal 工件：调用与正式读取完全相同的本机 GPG、目录 / SHA / schema /时间校验，只报告采集时间与有效性，不改本机正式模式、不写缓存、不启动采集。实际图表另使用独立 bundle 的验收程序运行。
