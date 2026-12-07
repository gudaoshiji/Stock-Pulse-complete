# REST API 契约

| 方法及路径 | 参数 | 返回 |
|---|---|---|
| GET /api/v1/health | 无 | status, data_source, timestamp |
| GET /api/v1/stocks/search | q（可空，最多64字符） | items: Stock[] |
| GET /api/v1/stocks/{symbol}/quote | 股票代码 | Quote |
| GET /api/v1/stocks/{symbol}/history | range=1D/5D/1M/1Y | symbol, range, points, is_mock |

Stock: symbol, name, market, exchange, currency, is_index。
Quote: Stock + price, change, change_pct, open, prev_close, high, low, volume, turnover, pe, market_cap, as_of, is_mock。价格以对应币种或指数点表示；change_pct 单位百分比；PE、市值允许 null。as_of 是模拟样本当地时间，不是当前更新时间。
History.points: time, open, high, low, close, volume。1D 为最后一日5分钟数据；5D 为最后5个模拟工作日5分钟数据；1M 为22个工作日日线；1Y 为252个工作日日线。均为近似样本周期，不是精确自然月或真实交易日历。

错误：400 非法代码格式，404 未支持代码，422 参数校验失败。FastAPI 的 detail 字段为错误提示或参数错误列表。搜索无匹配返回 200 + 空数组。

## A 股场外公告 API（独立于行情 API）

| 方法及路径 | 参数 | 返回 |
|---|---|---|
| POST `/api/intel/fetch` | JSON `{ "query": "600519", "limit": 1..10 }`；query 可为 A 股代码或公司名称 | 股票映射、`total`（候选公告数）、`new`、`duplicate`、`failed`，以及逐条处理状态 |
| GET `/api/intel` | `query` 可选（代码/名称/标题/正文）、`source` 可选、`limit` 1..100、`offset` | `total`、分页信息及公告记录，含 raw/clean 文本和 `parse_status` |

抓取源为巨潮资讯。列表最多 10 条，PDF 每份最大 20 MiB，网络请求设置超时并按至少 350ms 间隔节流。成功状态 `extracted`；空白扫描件为 `empty_text`；下载或解析失败保留 `parse_status`，不生成假正文。数据库位置由 `A_SHARE_INTEL_DB` 环境变量指定，默认 `backend/data/a_share_intel.sqlite3`。服务不自动定时抓取；公开展示须另行核查数据授权。
