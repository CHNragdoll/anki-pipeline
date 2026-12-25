# 下载入口归因（分阶段启用）

GitHub Release 的 `download_count`、资产、徽章、历史快照和原始下载地址不由此模块改写。另一个指标统计**经过已标记入口的请求**，不是下载完成人数、唯一用户数或下载完成率。历史来源无法回填。复制 README 追踪链接到别处后仍标记为 README；无标记直链、广告拦截、离线或拒绝统计均可能不在来源报告内。不能把各来源占比外推到全部 GitHub 下载。

| 入口 | 识别与下载方式 |
| --- | --- |
| 新官网 | `kaoyan.dad.ac.cn` 的 HTML/原生 Release href 保持不变；已同意统计的真实用户点击，后台 POST 至同一官网 Worker。 |
| 旧站 | `chnragdoll.github.io/anki-pipeline/` 实际页面同上；Worker 按确切浏览器 Origin 归为 legacy，不依赖 Referer。两个域名分别存储浏览器偏好。 |
| 根 README | README 的 Release 下载按钮使用受限的 302；[逐文件 GitHub 原始直链清单](DIRECT_DOWNLOADS.md) 可完全绕过统计。GitHub 的 Markdown 本身不能安全运行本站脚本。 |
| 直达 Releases、其他项目 | GitHub 照常计数；没有可靠入口标记，不分摊，也不凭空加入“研习室”。 |

## 本地开发

- `deploy/kaoyan/download-sources.mjs` 集成到现有 Worker：`POST /api/download-source/click?asset=…`（只接受两个站点的 Origin），`GET|HEAD /api/download-source/readme?asset=…`（只生成本仓库指定格式 Release URL 的 302），`HEAD /api/download-source/health`，所有者专用 `GET /api/download-source/report`。
- 页面生成器从当前 README 和实际选用的 Release 文件生成 `download-source-catalog.json`。只有清单精确命中的文件才写库。即便没有 D1、文件新旧版本尚未同步或上报失败，302 仍返回原始合法 Release 链接；网页下载完全不等待统计服务。
- D1 只存北京时间日、入口、Release、文件名、公开科目及覆盖年份／版次、计数。无需 IP、Cookie、完整 Referer、指纹或个人名单。遵循 DNT/GPC，跳过 HEAD、已知爬虫与预取，网站端对同一页的短时间重复点击做去抖；不做跨浏览器/跨标签识别或宣称去重人数。README 为服务器无 Cookie 聚合，不能读取网站的 localStorage 拒绝选项；逐文件直链可完全绕过该入口。网站来源沿用原有全量/有限统计选项；未同意且非允许地区默认不请求。云服务商的基础设施日志不是本表；部署者须单独检查日志/保留策略。
- `node --test tests/test_download_sources.cjs tests/test_download_analytics.cjs tests/test_ga4_worker.cjs`（Node 22.13+）；`python3 -m unittest tests.test_download_sources tests.test_project_download_slots tests.test_library`。本地只生成预览，不会改 README：`python3 scripts/download_sources.py preview > /tmp/download-source-README.md`。
- 运行 `DOWNLOAD_ATTRIBUTION_ENABLED=1 python3 scripts/render_exam_pages.py <已建空目录>` 生成真实各科网页。无 GA4 ID 也可使用来源统计，不会因此加载 Google。构建 `bash apps/star-roster/build.sh '<临时路径>/Star 记录.app'`；不要覆盖用户已安装应用来做验证。

## 上线顺序与重新部署（未配置时默认不计数）

1. 正常生成/发布 Pages 后，检查新目录清单是否与当期 Release 一致；保留现有官方直链。
2. 为现有 `anki-pipeline-kaoyan` Worker 创建 D1，应用 `deploy/kaoyan/download-sources.sql`，配置 `DOWNLOAD_SOURCES_DB` 绑定。在 Worker 设置随机 `DOWNLOAD_SOURCE_REPORT_TOKEN` secret；同名 Actions secret 仅供采集任务读取。不要把实际 ID、凭据或所有者报表放入 README、公开 JSON、日志或代码。生产更新必须保留既有域名、绑定和其他环境变量。
3. 部署 Worker，设置 Worker 的 `DOWNLOAD_ATTRIBUTION_ENABLED="1"`。确认 `HEAD /api/download-source/health` 返回 200 和 `X-Download-Source-Version: 1`。无授权读取 report 应为 401；经正确授权应得到带日期范围的 v1 报表。未配置数据库或读取异常要视为不可用，不能当零。
4. 设置 GitHub Actions Repository Variable `DOWNLOAD_ATTRIBUTION_ENABLED=1`。下次正常 Pages 更新后，在两个域名分别核对一次：保持原 href、允许统计后产生独立请求、关闭统计照常下载。旧 .io 是独立入口；若未来平台自身先 301 到新站而不保留标记，则不能倒推出旧站。
5. 在独立分支运行 `python3 scripts/download_sources.py activate`。它先用不计数的 HEAD 验证后端和**每条**真实 302 的 Location，全部成功才生成 `docs/DIRECT_DOWNLOADS.md` 并更新 README。检查 README、来源目录及已有下载栏目/官网渲染，再提交启用 PR。后续更新 README 中的文件也同步更新直链清单；重复运行 activate 会校验并刷新清单。任何时候可用 `python3 scripts/download_sources.py rollback` 恢复 README 全部直链。
6. Star 记录 → 项目数据 → 下载来源。现有采集流程只把近 30 天的统计**加密快照**交给已能解密归档的用户；报告失败或未配置保留上次快照。面板可按最近一次报告的当日、7 天、30 天及科目、已知覆盖年份／版次、Release、格式过滤；不拿 GitHub 总量减入口数据假算“其他”。精确文件名可区分对应版本，跨年资料不推断为某一考试年份。原「下载」「下载栏目」不变。

## 回滚

先恢复 README 为原直链，再关闭站点变量并重建 Pages；最后关闭 Worker 计数，保留已发布的 302 路由供旧链接继续跳转。不要直接撤掉仍有书签引用的路由，也不要删除历史 D1 数据。未部署或初始化前，没有可报告的历史来源数据。
