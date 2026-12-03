# REST API 契约

| 方法及路径 | 参数 | 返回 |
|---|---|---|
| GET /api/v1/health | 无 | status, configured data_source, timestamp |
| GET /api/v1/market-data/stats | 无 | 脱敏真实行情请求/缓存计数，仅进程内累计 |
| GET /api/v1/stocks/search | q（可空，最多64字符）, mode=mock/real, expand（真实源是否扩展搜索，默认 true） | items: Stock[] |
| GET /api/v1/stocks/{symbol}/quote | 股票代码, mode=mock/real | Quote |
| GET /api/v1/stocks/{symbol}/history | range=1D/5D/1M/1Y, mode=mock/real | symbol, range, points, is_mock, is_stale |

Stock: symbol, name, market, exchange, currency, is_index。
Quote: Stock + price, change, change_pct, open, prev_close, high, low, volume, turnover, pe, market_cap, as_of, is_mock, is_stale, data_source。`data_source` 为 `mock`、`alpha_vantage` 或 `alpha_vantage_demo`。供应商官方 demo key 的演示样例明确标为 `alpha_vantage_demo` 且 `is_mock=true`，不能作为真实行情引用。价格以对应币种或指数点表示；change_pct 单位百分比；turnover、PE、市值允许 null。Mock `as_of` 为模拟样本时间，真实模式使用上游最近交易日。`is_stale` 表示发生上游错误后返回了许可保留期内的缓存值。
History.points: time, open, high, low, close, volume。Mock 1D/5D 为模拟 5 分钟数据、1M 为22个工作日日线、1Y 为252个工作日日线。Alpha Vantage 免费适配器的 1D 为最新日线 candle，5D/1M 为日线，1Y 为周线。真实历史深度及延迟受 API Key 套餐限制。`History` 同样返回 `is_mock`、`is_stale` 和 `data_source`。UI 在真实模式禁用名为“分时”的周期按钮，并默认选择 5D 日线。

错误：400 非法代码格式，404 未支持代码或上游无该标的，422 参数校验失败/真实源尚未配置的代码，429 上游调用限流，502/503 上游网络、权限或服务错误。FastAPI 的 detail 字段为错误提示或参数错误列表。搜索无匹配返回 200 + 空数组。真实模式失败时不回退到 Mock。

真实模式下搜索长度至少 2 的未知关键词时，后端调用 Alpha Vantage `SYMBOL_SEARCH`；`expand=false` 的输入联想只查本地目录，避免每次击键消耗免费额度。内置已验证代码和空查询也走本地目录。`/api/v1/market-data/stats` 统计实际尝试的上游请求（包含重试）、接口分类、内存缓存命中、未命中、过期缓存回退和 SQLite 命中。统计范围为本进程生命周期，不包含 Key、请求 URL、搜索词或标的代码。
