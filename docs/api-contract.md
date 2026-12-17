# REST API 契约

## 第三次作业真实数据

- GET `/api/v1/market/600519/daily?start=2026-01-01&end=2026-12-16&period=day&refresh=false`。股票可带 SH/SZ 前后缀。start/end 可省，闭区间。period 为 day、week 或 month，refresh 强制检查上游。返回 security_id、name、source、adjustment、timezone、volume_unit、amount_unit、fetched_at、last_day、status、period 和升序 bars。last_day 是缓存最新交易日。查询日期限定输出，提前保留历史用于预热，end 在聚合前截断。范围外返回空数组。仅查询已积累的窗口，不回补任意远期历史。
- GET `/api/v1/market/600519/benchmark?refresh=false`。按最近 5、20、60、120、250 个交易间隔返回 returns。每项含 start、end、stock_pct、index_pct、excess_pp，端点不齐为 null。指数标识 INDEX:SSE:000300。refresh 在这里针对指数。
- GET `/api/v1/market/600519/comparison?sessions=65&refresh=false`。返回相同交易日交集的 `points`，每项 `stock_pct`、`index_pct` 都以 `start` 的 0% 为基线。sessions 为两端间交易日数，0 表示可用全量；最多640。返回实际 start/end、三项区间结果和双方缓存状态。沪深300不可用时返回503，不影响daily端点。
- GET `/api/v1/market/600519/events/2026-12-14` 是事后事件复盘专用端点。返回T日OHLC、沪深300、20日量均值，以及以实际个股交易日计算的T+1/3/5/10收盘收益；双方日期必须相同。结果状态 `available`、`not_due`、`insufficient` 或 `missing`。该端点不属于daily bars技术特征，AI特征流水线和回测特征构造必须排除；仅在事件复盘上下文中读取。
- 状态 network / cache / stale 表示刚从上游通过校验、命中检查缓存、上游失败使用旧缓存。无可用行情报 503，代码、交易所或参数不合法报 422。字段定义见 [行情文档](market-dashboard.md) 和 FastAPI /docs。
- 健康检查返回 `market_mode`、`data_source`、`daily_source=tencent` 和 `daily_adjustment=none`。正式默认 `market_mode=real`、`data_source=real`；测试/演示模式才返回mock。健康检查不联网，不能证明当时外部接口可用。
- 正式模式下 `/api/v1/stocks/search`、`/quote`、`/history` 和 `/demo` 返回404。旧Mock服务只在显式 `MARKET_MODE=test` 或 `demo` 时可用，前端自动化测试应打开 `/demo?demo=1`。

## 原有接口

| 方法及路径 | 参数 | 返回 |
|---|---|---|
| GET /api/v1/health | 无 | status, data_source, timestamp |
| GET /api/v1/stocks/search | q（可空，最多64字符） | items: Stock[] |
| GET /api/v1/stocks/{symbol}/quote | 股票代码 | Quote |
| GET /api/v1/stocks/{symbol}/history | range=1D/5D/1M/1Y | symbol, range, points, is_mock |
| POST /api/intel/securities/search | query（1..64字符）, market可选 | source, items[]；证券代码、名称、市场、交易所、security_id |

Stock: symbol, name, market, exchange, currency, is_index。
Quote: Stock + price, change, change_pct, open, prev_close, high, low, volume, turnover, pe, market_cap, as_of, is_mock。价格以对应币种或指数点表示；change_pct 单位百分比；PE、市值允许 null。as_of 是模拟样本当地时间，不是当前更新时间。
History.points: time, open, high, low, close, volume。1D 为最后一日5分钟数据；5D 为最后5个模拟工作日5分钟数据；1M 为22个工作日日线；1Y 为252个工作日日线。均为近似样本周期，不是精确自然月或真实交易日历。

错误：400 非法代码格式，404 未支持代码，422 参数校验失败。FastAPI 的 detail 字段为错误提示或参数错误列表。搜索无匹配返回 200 + 空数组。

## 课程场外信息 API（独立于 Mock 行情）

`POST /api/intel/securities/search`复用巨潮证券解析接口提供实时名称/代码候选，不抓公告、不返回完整证券目录。名称有多匹配时，客户端须展示市场/交易所/代码并让用户选择。搜索候选的可访问性不代表已获授权缓存/展示，也不代表全市场目录完整。普通用户输入股票代码或名称后，选择候选会先显示本地记录，再自动检查同一证券的巨潮公告；用户无需区分本地查询与外部采集。普通资讯关键词仍只搜索本地索引，因为巨潮证券搜索不是通用新闻全文搜索。空输入搜索会被前端拦截。

`POST /api/intel/fetch` 的默认来源是巨潮：

```json
{"query":"SH600519","source":"cninfo","limit":10,"refresh":false,"page":1,"days":180,"automatic":true}
```

支持来源返回的代码及市场限定形式：`SH600519`/`600519.SH`、`SZ002594`、`BJ920002`、`NEEQ430047`、`HK00700`/`700.HK`，以及公司名。未带市场限定的名称若多证券匹配会返回422并列出市场限定候选。北交所/新三板/港股请求通过`market=CN_A`、`CN_NEEQ`、`HK`限定；`CN_A`覆盖沪深北A股，返回记录仍带具体exchange。真实端到端小样本已验证沪深、北交所和港股；新三板旧代码映射也已验证，但巨潮当前将所测旧代码的公告`secCode`重定向到现行北交所代码，**尚未找到仍由该接口以新三板代码发布的独立公告样本**，因此不能称为新三板当前市场覆盖。以上也不代表任何市场公告完整覆盖或转载授权。`limit` 1..10；`days` 1..365，默认只取近180天；`page` 1..10000。巨潮响应提供该日期窗的`source_total`和`has_more`，页面的“加载更多”会按来源分页写入后再显示。

证券选择默认执行一次真实来源检查，即使本地已有部分记录。相同来源、统一证券身份、页码和日期窗五分钟内的自动检查复用持久SQLite检查时间与分页元数据，避免每次点选重复请求；手动“更新该证券公告”会跳过此短缓存，强制重新检查。自动检查结果仍先显示本地已存记录，更新失败时保留这些结果。分页读取仍按`pageSize<=10`和来源间隔限速运行。

巨潮证券搜索结果的`category`不总能区分交易场所：北交所920002和旧新三板代码430047在该接口中均标为“A股”，港股00700标为“港股”；A股证券的组织ID也可能采用`gshk`前缀，故必须优先依据类别、代码及公告证券字段，不能单靠组织ID判断交易所。公告列表参数逐样本实测：沪深`sse/szse`、北交所`sse`、港股`hke`可用；新三板旧代码样本使用`sse`返回的是当前北交所公告。参数实测可用不代表源方公开承诺它们是永久市场标识。诺思兰德430047、星昊医药430017、同辉信息430090等旧代码查询返回的公告`secCode`分别为现行920047、920017、920090；系统按当前证券代码归为北交所并保留旧代码别名。对独立的新三板当前公告，源端覆盖仍待验证。若公告批次`secCode`不一致或来源映射含糊，应停止/报告，不强行归一。

JuFlow 复用的公开文章采集（每次一篇）：

```json
{"source":"juflow","url":"https://youzhiyouxing.cn/n/materials/2153"}
```

仅允许 HTTPS `youzhiyouxing.cn/n/materials/<id>`、`www.tgb.cn/a/<id>` 的无查询参数/片段链接；先获取 robots，再请求文章，拒绝未确认策略、跳转/登录/挑战页、无正文或未命中唯一文章。不遍历订阅、评论、图片，不使用 Cookie/RSSHub。此分支只限本地课程使用，公开展示、长期采集和转载权限未确认。

采集响应：`total`、`new`、`duplicate`、`failed`、`items[]`；兼容指导书字段 `fetched=total`、`inserted=new`、`skipped=duplicate`。还返回`stock_code`、`company_name`、`market`、`exchange`、`security_id`、`page`、`days`、`source_total`和`has_more`。五分钟自动缓存命中时返回`cache_hit=true`和上次来源分页元数据；手动请求不命中该缓存。`failed` 是正文获取/解析未成功数，可能与新增元数据记录重叠，不能将四个数相加。采集起点网络失败返回502，不把它当成功零条；证券无匹配404，输入/多匹配422，同进程已有抓取409。

正文成功状态 `extracted`，无文字 `empty_text`、异常字形/混合Unicode脚本/未分配码位等损坏状态为`low_quality`、下载/解析错误为`download_error:*`/`parse_error:*`。低质量PDF原始提取保留在SQLite后台，`clean_content`置空，不参与正文分类或正文关键词评分；查询API不向浏览器返回低质量原始正文，仍返回标题、证券身份、来源、时间和原文链接。

`GET /api/intel` 参数：

| 参数 | 取值/含义 |
|---|---|
| `query` | 代码（含SH/SZ/BJ/NEEQ/HK前缀或`.SH/.SZ/.BJ/.NEEQ/.HK`后缀）、公司名、标题或清洗正文关键词；最多64字符，字面匹配 |
| `market` | 空、`CN_A`（沪深北A股）、`CN_NEEQ`、`HK`；与`query`可共同使用 |
| `source` | 空/`all`、`cninfo`、`juflow`，或实际来源名“巨潮资讯网”“有知有行”“淘股吧” |
| `limit` / `offset` | 1..100 / 0..100000 |
| `sort` | `time`最新优先（默认）、`time_asc`最早优先或`relevance`相关性优先；相关性排序返回逐条评分依据 |
| `security_id` / `keywords` | `scope=stock`时可传完整统一证券ID进行精确跨市场筛选；`keywords`为相关性评分词，以`|`、逗号或空格分隔 |
| `scope` / `target` | 基础多标签`market`/`industry`/`stock`；`target`须与`scope`同用；证券target也规范前后缀 |

返回 `total,limit,offset,items[]`。每项包含：`id`、`source_item_id`、`stock_code`、`market`、`exchange`、`security_id`、`security_aliases`、`company_name`、`source`、`title`、`raw_content`、`raw_content_available`（低质量记录原文在后台保留时为true）、`clean_content`、`url`、`published_at`、`published_raw`、`time_precision`、`time_zone`、`fetched_at`、`parse_status`、`quality_report`、`content_kind`、`content_hash`、`labels[]`、`cleaning_actions[]`、`provenance[]`。低质量记录的`raw_content`、兼容字段`raw_text`和清洗字段为空，避免乱码进入用户页面；原始内容只保存在本地SQLite。兼容旧字段`announcement_id`、`clean_text`、`source_url`。

时间是ISO8601或仅日期字符串。未知时间为null，精度`unknown`；只给日期时为`day`，不补午夜；巨潮保留原始epoch字符串，规范结果为UTC，精度`millisecond`。无时区的中国站点年月日时分按Asia/Shanghai假设并在`time_zone`明确记录。不会采用JuFlow抓取时刻作为源发布时间。

标签含`scope,target,status,basis,evidence`。来源代码为`source_declared`，词典为`candidate_association`，原站公司名链接为`needs_entity_verification`；均不是市场影响或真假确认。不把“A股股份”自动标为大盘，不把社交@用户名当证券。社交来源没有证实代码时`stock_code`为空，只留名称候选；不把用户输入强行赋给文章。

相关性排序为解释型规则分：精确证券关联 +5；每个唯一标题关键词 +5（上限10）；每个唯一清洗正文关键词 +2（上限6）；实际发布时间在24小时内按`3 × max(0,1-age_hours/24)`计算新鲜度（上限3）。日期精度只有`day`时按日粒度计算；未知/无效发布时间新鲜度为0。结果返回`relevance_score`、`freshness_score`和`relevance_breakdown`，可逐项查看命中的关键词、时间依据及证券ID匹配。没有阅读量/评论量字段，所以热度分固定记为`not_available`，不纳入排序，也不将此排序称为真实热度。个股请求同时传完整`security_id`，后端只返回该统一证券ID下具有`stock/source_declared`关联标签的记录；证券代码文本匹配只用于搜索，不作为个股归属证明。

存储默认 `backend/data/a_share_intel.sqlite3`，可用`A_SHARE_INTEL_DB`修改。`security_id`格式为`市场:交易所:来源代码`（例如`CN_A:BSE:920002`、`CN_NEEQ:NEEQ:430047`、`HK:HKEX:00700`），证券代码始终保留前导零。内容哈希纳入security_id；来源编号主键为来源+security_id+编号；观测和别名同样含统一证券身份，防止跨市场碰撞。旧库启动迁移前自动生成`<db>.pre-market-migration.bak`，再补市场字段并保留原raw/clean记录；旧市场仅根据可识别的代码模式推断，无法判断的证券标为UNKNOWN/未关联，不回填虚构市场。研究/试运行时仍建议先在数据库副本上验证并保留用户级备份。

巨潮默认用稳定元数据指纹（标题、时间、附件路径/大小等）复用已成功提取正文；第二次仍真实请求证券映射与公告列表。`refresh=true`可强制重新下载核对附件；若源端悄悄替换正文而元数据完全不变，默认缓存不能发现，需强制核对。重复内容不会计为新增，正文变化会保留版本。历史新三板代码可能被源端映射为当前北交所`secCode`，响应和数据库按来源实际证券身份标注，并保留输入/旧代码别名供查询。

网络保护：巨潮请求间隔至少1秒，超时20秒，JSON限4MiB、PDF限20MiB/300页；JuFlow单页限2MiB，串行请求间隔2秒，无自动重试。代理由标准环境变量`HTTP_PROXY`/`HTTPS_PROXY`提供，不硬编码服务器或密钥。精确重复保存所有来源；尚未做复杂语义去重或自动事实核实。

前端已用纯文本节点展示可用的`clean_content`及正常记录的`raw_content`；低质量原始正文只保存在后台，页面提示查看原文。`raw_content`可能是外部HTML，不应直接innerHTML插入。

## 发布前复现与访问边界（4633153审查）

本接口没有身份认证，CORS仅约束浏览器跨域，不能防止其他客户端读取正文或发起采集。当前仅建议本机回环入口，未经授权不可公开真实库/API。前端已用纯文本节点实现raw/clean对照；安全渲染不等于获得内容转载许可。

完整页面及API统一访问`http://127.0.0.1:8000/`。现有5173开发代理只有GET，POST`/api/intel/fetch`实测501；不要从该代理进行本轮CP1–CP3复现。只为测试代理而向后端发起的无效空query，8000直连实测422，未触发外部采集。

从全新空库复现不需要私有样本：按README启动后，GET`/api/intel`应为total0，再通过页面/POST获取600519的10条、立即再获取并比较total/new/duplicate/failed及ID集合，最后GET按代码/公司名/关键词检查双文本。来源网络失败时按实际状态记录，不能要求返回预设10条或伪造0失败。若源端列表更新，新增数允许非0，但须记录新旧公告编号。

时间筛选注意：前端显示北京时间，day精度只显示日期；查询排序使用SQLite时间值排序，但跨源day字段没有精确时刻。精确正文哈希不做语义合并；`refresh=true`可以检查正文在元数据未变化时的替换，默认缓存不能保证发现这类静默修订。

部分验收/研究脚本依赖不随代码发布的私有存档，不能把缺存档失败等同API不可运行。公开clone的核心单元测试、smoke、原行情浏览器脚本及手动实时CP流程不要求这些旧存档，详见README和`RELEASE_READINESS_REVIEW.md`。
