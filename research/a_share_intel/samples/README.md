# 本地真实响应样本

这些文件是 2026-12-06 实际向东方财富、巨潮资讯网公开接口发起请求后保存的原始 JSON 响应，外层记录请求参数、UTC 抓取时间、HTTP 状态和 `raw_response_body`。它们不是 Mock，也不是产品缓存。

为保留本地调试样本，同时避免将源站响应误发布到代码仓库，样本 JSON 默认由本目录 `.gitignore` 排除。发布前仍需核对数据源的最新许可条款。

- `eastmoney_ann_600519.json` / `eastmoney_ann_300750.json`：东方财富个股公告列表。
- `cninfo_lookup_*.json`：巨潮代码/名称检索，验证代码与关键词映射。
- `cninfo_ann_600519.json` / `cninfo_ann_300750.json`：巨潮公告检索结果。
- `eastmoney_news_*.json`：东方财富新闻流；按关键字参数请求后各响应首批列表一致，用于记录过滤未通过。
- `eastmoney_news_missing_client_error.json`：缺少必需 `client` 参数时的真实业务错误响应。
