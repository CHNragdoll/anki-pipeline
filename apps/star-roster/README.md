# Star 记录（macOS）

用于查看 anki-pipeline 的项目数据、Star 增减与名单、Fork 记录，以及本地提交图和文件差异。公开统计来自 [GitHub Pages](https://chnragdoll.github.io/anki-pipeline/analystic/)，Git 记录读取本地检出。

## 构建和打开

App 最低支持 macOS 14。构建需要 macOS 15 SDK 或更新版本（Xcode 16 或对应版本的 Xcode Command Line Tools）。从 anki-pipeline 仓库根目录运行：

```sh
bash apps/star-roster/build.sh
open 'apps/star-roster/Star 记录.app'
```

脚本以当前 Mac 的架构构建并使用临时签名，默认输出到源码目录。也可将自定义 `.app` 路径作为第一个参数。

若需随 App 提供离线下载栏目，可用 `STAR_METRICS_PREVIEW_HTML` 指向通过 `scripts/project_metrics.py --snapshot …` 生成的 `index.html` 后构建。App 优先使用公开站，在线栏目不可用时显示带采集时间的内置快照。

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

「整点采集」仅在 App 运行期间按北京时间整点调度，错过整点时检查本小时的手动运行记录再补采；请求结果不明确时先核对运行记录，避免盲目重发。若已有独立定时采集器，可关闭该开关，避免并行调度。整点开关和现有凭据均保存在本机，不随源码发布。

「Git 记录」的工作区检查独立于提交历史。工作区或远端同步超时时保留可读的历史并显示状态；iCloud 尚未下载的 .gitignore 可以使用 Git 索引中的规则，避免以空的工作区误判。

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
