# 官网 GA4：高级同意模式与地区门控

本改动仅涉及 Anki Pipeline 资料库的 Pages 页面和现有 kaoyan.dad.ac.cn Worker。
它不改变 GitHub Release 下载统计，也不新增后端/数据库。

## 访客选择

- 未知地区、旧 GitHub Pages 直访及尚未经审核地区默认不加载 Google 标签。
- 经审核并进入 Worker 明确 allowlist 的地区：首次访问默认无 Cookie 有限测量；
  首屏提示数据发往 Google，并立即提供关闭按钮。
- 完整分析 Cookie 只在访客主动同意后开启；用户也可明确选择仅无 Cookie 测量。
- 已存储的 `yes`/`no` 保持原含义。明确拒绝、撤回、GPC/DNT 优先，
  将 Google 官方 `ga-disable-<measurement id>` 设为 true；不把拒绝重新解释成有限测量。
- 所有模式下 `ad_storage`、`ad_user_data`、`ad_personalization` 都为 denied；
  不使用广告个性化、Google signals 或 URL passthrough。页面和下载事件不传查询参数，
  referrer 只取 origin。原 `site_page_view`、`site_download_page`、`release_download_click`
  事件名称不变，切换模式不重复计页面或首次转换。
- 不能撤销已经传出的历史数据，需另行处理历史数据请求。

无 Cookie 测量仍可能把请求和事件信号传给 Google，不等于绝对匿名，也不自动等于合法。
GA4 模型估算也不保证能补齐 UV。正式上线前应根据目标地区法律、实际数据用途及站点通知
审查默认测量是否合法；广告保持关闭。Google 官方参考：
[Consent Mode](https://developers.google.com/tag-platform/security/concepts/consent-mode)、
[Privacy settings](https://developers.google.com/tag-platform/security/guides/privacy)。

## Worker 启用步骤

`deploy/kaoyan/wrangler.toml` 的 `GA4_LIMITED_REGIONS` 默认为空。
仅在站点所有者确认该地区具体方案已通过隐私合规审查后，填写逗号分隔的两位国家代码，
或国家-地区码。美国必须填到州，不能只填 US；欧洲经济区、英国、瑞士、中国及
未知地区作为额外保守保护不启用默认有限测量。布置时绝不能用语言、时区或自行 IP 推断
代替 Cloudflare 提供的 request.cf 地理字段。

Worker 只在请求合格时给既有 Google 标签的独立脚本加地区标记，不改变上游静态页面。
相关 HTML 返回 private/no-store，不沿用共享 ETag/Last-Modified，静态资源维持原缓存。
GPC/DNT 请求同时获得客户端强制关闭标记。旧 Pages 直访没有 Worker 地理标记，所以仍是 opt-in。

发布顺序建议：先合并静态脚本及模板，完成现有 Pages CI；确认生产站点加载 v3；
再部署现有 Worker（空 allowlist 不会扩大统计范围）。
确认并批准具体地区之后才调整变量并重新部署。

部署后检查：不触发任何隐私同意的旧 Pages、未知/受限地区、GPC/DNT 与已拒绝用户均
不加载 Google 标签；经确认区域的首次无 Cookie 访问可看到 denied consent 且无分析 Cookie；
接受后才出现 analytics_storage granted；拒绝后不再产生新 GA4 请求。
使用无痕独立浏览环境、网络请求和 Google Tag Assistant 核实（不要仅看数据层）。
若 GA4 管理后台打开了额外的增强型衡量事件，应检查其是否符合当前披露及事件计量设计。

本地回归：`node --test tests/test_download_analytics.cjs tests/test_ga4_worker.cjs`。
这些测试覆盖语义和 Worker 条件/mock；不替代真实 Cloudflare/GA4 生产网路验收。
