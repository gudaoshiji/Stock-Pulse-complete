# 项目验证记录

## V2.0 本地变更

- 真实适配器：`backend/app/real_data.py` 使用 Python 标准库 `urllib` 调用 Alpha Vantage，无新增运行依赖。
- 来源切换：`MARKET_DATA_MODE` 控制页面初始来源，REST 请求的 `mode=mock|real` 可显式选源。Mock 仍是默认值，真实失败不会自动回退至模拟数据。
- 配置：`ALPHA_VANTAGE_API_KEY`、`ALPHA_VANTAGE_SYMBOL_MAP`、`MARKET_DATA_PROXY`、超时、成功缓存 TTL 和 stale TTL 均通过环境变量配置。仓库未加入真实密钥。
- 搜索与用量：真实模式通过 `SYMBOL_SEARCH` 查找目录外证券；空查询及本地目录代码不消耗 provider 请求。`/api/v1/market-data/stats` 汇总去标识的实际请求、函数类型与缓存计数。
- 持久缓存：SQLite OHLC 缓存由 `MARKET_DATA_PERSIST_CACHE` 显式启用，默认关闭，保存路径可配置且忽略于 Git。Alpha Vantage 官方条款把向其他人提供行情访问列入商业用途，免费 Key 对外展示及持久保存须先取得明确许可。
- 缓存回归：真实报价与不同历史周期复用同一日线请求；输入联想不会触发 provider 请求；SQLite 持久 OHLC 缓存可在 adapter 重建后命中，并有 TTL/stale TTL 清理。
- 数据校验：真实响应标记 `is_mock=false`；API key 不存在、未配置代码、限流、无效字段、代理/网络错误和供应商权限错误均有明确处理。只有许可缓存期限内的旧数据可在上游失败时返回，并以 `is_stale=true` 标记。
- 周期：报价及 1D/5D/1M 共用 Alpha Vantage 免费 `TIME_SERIES_DAILY` 紧凑日线；1Y 使用周线。Quote 和 History 由同一日线缓存计算，末收一致。真实模式禁用分时并默认切到 5D。真实模式热门列表按需查询，避免启动时并发耗费免费额度。
- 覆盖边界：默认真实源清单为 AAPL、NVDA、TSLA、MSFT。已有目录标的可用 `ALPHA_VANTAGE_SYMBOL_MAP` 映射。其他市场和指数代码没有完成真实 Key 的逐项验证。

## 实际验证结果

| 检查 | 环境及结果 |
|---|---|
| Windows API 测试 | Python 3.13 环境，`python -m pytest backend/tests -q`：38 passed，1 条 Starlette / AnyIO 弃用提示。 |
| Linux API 测试 | WSL Ubuntu 22.04 / Python 3.10.12，`bash scripts/test.sh`：38 passed，1 条相同弃用提示。 |
| 前端语法 | `npm --prefix frontend run check`：通过。 |
| HTTP smoke | Windows 与 Linux 均实际启动 Uvicorn，首页、静态资源、健康、报价和历史检查通过。 |
| 原有 Chromium E2E | V1 查询、图表、主题、颜色、错误重试、搜索、响应式视口及无 JS 异常检查通过。 |
| 当前正式 Key 真实请求 | 未执行。当前本地进程没有 `ALPHA_VANTAGE_API_KEY`，项目目录与父目录也没有 `.env`。已提供安全的本地环境变量配置步骤，不能声称本次正式 Key 请求成功。 |
| Alpha Vantage demo 边界 | 之前曾用官方 `demo` Key 请求 `GLOBAL_QUOTE`，可用于接口演示；其日线接口返回申请正式 Key 的提示，因此不能用于当前免费日线适配器的真实上游验证。 |
| 免费周期与启动请求 | 真实模式 1D 的免费日线快照保留于 API，页面禁用分时控件、默认使用 5D，并显示免费源不提供分时的说明。真实模式热门卡片不再启动时批量请求行情，点击后按需请求。 |
| 错误状态与来源隔离 | 自动化 E2E 验证首次行情加载失败后不再显示加载占位且 `aria-busy=false`；真实请求失败后 Mock API 仍可独立响应。 |
| 错误处理测试 | 自动化测试验证缺 Key、未映射标的、API 限流、网络超时、旧缓存 stale、Mock/真实 API 契约。 |
| 真实请求统计 | Mock 模式访问 `/api/v1/market-data/stats` 返回 0 个外部请求。fixture 测试确认真正调用传输层才增加按函数计数，重复缓存读取命中计数增加且统计中不出现 Key。 |

本次未使用正式 Key 请求上游，因为当前本地没有配置 Key。申请免费 Key 的方式、额度、延迟与公开展示许可限制见 `README.md` 和 `REAL_DATA_PLAN.md`。完整市场覆盖和学校服务器代理访问仍未由本地测试证明。

## 部署边界

本次仅在 `feature/real-data` 本地开发，未连接学校服务器、未改动已部署 V1。免费计划不提供美股实时或 15 分钟延迟行情；当前实现按上游最近交易日提供数据。供应商公开资料没有明确确认免费教育 Key 可用于不特定公众访问的网站展示，获得明确授权前，线上版本应继续使用 Mock。
