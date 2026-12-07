# 架构

浏览器 → 原生 JavaScript 模块（frontend/src/app.js）→ API 客户端（api.js）→ FastAPI 路由（backend/app/main.py）→ 代码校验及 MockDataAdapter（data.py）→ Pydantic 模型（schemas.py）→ JSON → DOM/SVG 渲染（chart.js）。

独立 A 股场外信息流水线位于 `backend/app/intel/`，不改变行情 DataAdapter 或现有 UI：CNINFOAdapter 解析证券代码/名称并按频率限制查询公告元数据、下载公告 PDF；IntelService 使用 pypdf 提取原始文本、保守清洗和分类；AnnouncementStore 用 SQLite 保存完整解析状态。公告以“来源 + 公告编号”唯一约束幂等入库，失败解析只保留明确状态与空文本，不伪造正文。数据库默认在 `backend/data/a_share_intel.sqlite3`，可由 `A_SHARE_INTEL_DB` 修改，该文件应保持本地私有。

开发：静态前端代理进程 5173 + FastAPI 8000。生产：FastAPI 先注册接口，最后挂载独立前端静态资源；浏览器始终通过相对路径请求 API。生产不需要 Node、Docker、Nginx。DataAdapter Protocol 定义数据源边界；为简化课程工程，服务层的校验逻辑与路由在 main.py 中，未另建空目录。

Mock 使用 SHA-256 对代码及交易样本日期确定性播种，生成 5 分钟 OHLCV，然后聚合为日线。所有周期来自同一序列；固定样本日 2026-11-27，使用简化工作日历（不模拟节假日、半日交易或真实交易所时区变化）。指数成交量和成交额也是模拟量，PE、市值不适用时为 null。没有实际股票行情、实时推送、数据库或交易功能。
