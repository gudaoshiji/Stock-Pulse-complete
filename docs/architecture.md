# 架构

浏览器 → 原生 JavaScript 模块（frontend/src/app.js）→ API 客户端（api.js）→ FastAPI 路由（backend/app/main.py）→ 代码校验及 MockDataAdapter（data.py）→ Pydantic 模型（schemas.py）→ JSON → DOM/SVG 渲染（chart.js）。

独立 A 股场外信息流水线位于 `backend/app/intel/`，不改变行情 DataAdapter 或现有 UI：CNINFOAdapter 解析证券代码/名称并按频率限制查询公告元数据、下载公告 PDF；IntelService 使用 pypdf 提取原始文本、保守清洗和分类；AnnouncementStore 用 SQLite 保存完整解析状态。公告以“来源 + 公告编号”唯一约束幂等入库，失败解析只保留明确状态与空文本，不伪造正文。数据库默认在 `backend/data/a_share_intel.sqlite3`，可由 `A_SHARE_INTEL_DB` 修改，该文件应保持本地私有。

课程基础后端收敛实现：API → CNINFOAdapter 或 JuFlowPageAdapter → 分来源processing → ContentStore。JuFlow的MIT抓取核心固定在`vendor/juflow/`，只提取一个已验证路径的公开文章，不启动JuFlow整套服务。`ContentStore`使用`intel_documents`（内容哈希唯一）、`intel_source_items`（来源编号唯一）、`intel_observations`（版本与来源追踪）、`intel_labels`四张表。旧`announcements`表和研究样本不删除；旧记录若在当前运行库内，仅在新表按原始文本重新保守清洗导入，保留旧表不变。原`cleaner.py`保留给已完成实验复核；当前业务使用`processing.py`，不再删风险/免责段落。失败/损坏正文保存raw而clean为空。

开发：静态前端代理进程 5173 + FastAPI 8000。生产：FastAPI 先注册接口，最后挂载独立前端静态资源；浏览器始终通过相对路径请求 API。生产不需要 Node、Docker、Nginx。DataAdapter Protocol 定义数据源边界；为简化课程工程，服务层的校验逻辑与路由在 main.py 中，未另建空目录。

Mock 使用 SHA-256 对代码及交易样本日期确定性播种，生成 5 分钟 OHLCV，然后聚合为日线。所有周期来自同一序列；固定样本日 2026-11-27，使用简化工作日历（不模拟节假日、半日交易或真实交易所时区变化）。指数成交量和成交额也是模拟量，PE、市值不适用时为 null。没有实际股票行情、实时推送、数据库或交易功能。
