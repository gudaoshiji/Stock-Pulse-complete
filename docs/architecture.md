# 架构

浏览器 → 原生 JavaScript 模块（frontend/src/app.js）→ API 客户端（api.js）→ FastAPI 路由（backend/app/main.py）→ `MARKET_DATA_MODE`/`mode` 选择 MockDataAdapter（data.py）或 AlphaVantageAdapter（real_data.py）→ Pydantic 模型（schemas.py）→ JSON → DOM/SVG 渲染（chart.js）。真实请求仅从后端经 HTTPS 发出，标准库 urllib 支持 `MARKET_DATA_PROXY`；密钥和缓存均留在服务端进程。

开发：静态前端代理进程 5173 + FastAPI 8000。生产：FastAPI 先注册接口，最后挂载独立前端静态资源；浏览器始终通过相对路径请求 API。生产不需要 Node、Docker、Nginx。DataAdapter Protocol 定义数据源边界；为简化课程工程，服务层的校验逻辑与路由在 main.py 中，未另建空目录。

Mock 使用 SHA-256 对代码及交易样本日期确定性播种，生成 5 分钟 OHLCV，然后聚合为日线。Alpha Vantage adapter 通过标准库获取紧凑日线/周线，动态搜索调用 `SYMBOL_SEARCH`。进程内 TTL 缓存按接口结果合并并记录脱敏调用统计。可选 SQLite 持久缓存默认关闭，只在 `MARKET_DATA_PERSIST_CACHE=true` 时写 OHLC 历史，不保存 API Key，并按 TTL 清理。没有盘中实时推送或交易功能。
