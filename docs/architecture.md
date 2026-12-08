# 架构

浏览器 → 原生 JavaScript 模块（frontend/src/app.js）→ API 客户端（api.js）→ FastAPI 路由（backend/app/main.py）→ 代码校验及 MockDataAdapter（data.py）→ Pydantic 模型（schemas.py）→ JSON → DOM/SVG 渲染（chart.js）。

独立场外信息流水线位于 `backend/app/intel/`，保留行情 DataAdapter 与原行情区域，新增 `frontend/src/intel.js` 信息工作台。CNINFOAdapter解析证券代码/名称及来源别名、查询公告/PDF；IntelService提取原始正文；processing做分来源保守清洗；ContentStore用SQLite存原始/清洗文本、市场/交易所/统一security_id、来源编号、含security_id的内容哈希、代码别名和候选标签。市场身份按来源类别、代码段、交易所提示和公告secCode综合判定；同一历史新三板代码可能由源站映射到当前北交所security_id。旧AnnouncementStore只为历史兼容/测试保留。数据库默认`backend/data/a_share_intel.sqlite3`，可由`A_SHARE_INTEL_DB`设置到私有路径。

课程基础后端收敛实现：API → CNINFOAdapter 或 JuFlowPageAdapter → 分来源processing → ContentStore。JuFlow的MIT抓取核心固定在`vendor/juflow/`，只提取一个已验证路径的公开文章，不启动JuFlow整套服务。`ContentStore`使用`intel_documents`（内容哈希唯一）、`intel_source_items`（来源编号唯一）、`intel_observations`（版本与来源追踪）、`intel_labels`四张表。旧`announcements`表和研究样本不删除；旧记录若在当前运行库内，仅在新表按原始文本重新保守清洗导入，保留旧表不变。原`cleaner.py`保留给已完成实验复核；当前业务使用`processing.py`，不再删风险/免责段落。失败/损坏正文保存raw而clean为空。

本分支完整开发/本地演示入口：FastAPI 8000先注册接口，最后挂载前端静态资源，浏览器通过相对路径请求API。前后端源码/职责仍分离，不需要Node、Docker或Nginx。旧5173开发代理只有GET，不能承载场外POST采集，详见README。DataAdapter Protocol仍定义原Mock行情边界，场外来源不写入或替换行情数据。

Mock使用SHA-256确定性播种并聚合行情，固定样本日2026-11-27，简化工作日历，指数成交量等也是模拟量。没有真实股票行情、交易或实时推送；**场外信息另有SQLite和真实外部网络依赖**，两条数据路径不要混淆。
