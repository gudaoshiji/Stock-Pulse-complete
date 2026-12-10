# A 股场外信息源调研与可行性验证

调研日期：2026-12-06（本地网络实测）  
工作分支：`feature/a-share-intel`，从 `main` 的 `1d28b75` 创建。  
范围：前期调研和公开接口可行性验证；不改现有页面、不部署、不购买服务。所有接口请求均为真实 HTTP 请求，未使用 Mock 数据。

## 结论摘要

- 公告接入可行。东方财富个股公告列表和巨潮资讯网公告检索均通过真实 HTTP 接口按代码取回贵州茅台（600519）和宁德时代（300750）的公告记录。两者都可作为公告源候选；建议首期以巨潮为公告主源、东方财富为交叉验证/备用源。
- 东方财富公告结果适合列表与链接跳转，返回股票代码、标题、展示时间、公告日期和文章标识。巨潮返回证券代码、名称、标题、毫秒时间戳及 PDF 相对路径；将附件主机 `static.cninfo.com.cn` 与相对路径组合后，实测 PDF 为 HTTP 200 `application/pdf`。
- 东方财富新闻列表接口虽然可连通且返回真实新闻，但此次按名称或代码传入 `keyword` 时，四次请求返回相同的全站新闻首批记录，结果中没有对应关键词。故本次**未验证通过个股新闻检索**，不能直接作为“按股票取新闻”的适配器。后续若要使用，应先找到并验证搜索页实际使用的接口，或把范围明确限定为全站新闻后在本地过滤（这种过滤不能补回服务端未返回的结果）。
- 公开接口没有可确认的 SLA、免费额度或允许再分发/持久化的明确许可证据。本次仅证明当前网络路径和样例请求可用，不等于获得授权或稳定性保证。用于课堂本地调试风险较低；公开部署、长期存储、完整转载公告/新闻正文前应核查各站最新服务条款并遵守访问频率限制。

## 当前项目架构与课程材料

当前 `main` 是前后端分离的 FastAPI + 原生 JavaScript 项目。后端 `backend/app/main.py` 暴露行情 REST API，由 `backend/app/data.py` 的 `DataAdapter` 边界接入行情适配器；项目没有文章实体、采集服务、清洗层或数据库。前端目前只展示行情。此分支不改变这些业务文件。

老师提供的 `a.html`（任务描述中称 `a(1).html`）指出课堂目标是至少一种真实 A 股场外信息源、清洗和幂等去重；建议保留原始与清洗文本、统一时间/代码、SHA-256 去重、SQLite 幂等写入和纯文本安全渲染。此处把指导书作为课程设计参考，不视为本阶段实施要求。

JuFlow（MIT License）可参考其统一 `ArticleItem`/`BaseAdapter`、按类型注册适配器、Scraper 共享请求/解析能力，以及文章存储的 fingerprint 唯一约束。参考源码：[仓库](https://github.com/rockbenben/juflow)、[适配器基类](https://github.com/rockbenben/juflow/blob/main/backend/app/adapters/base.py)、[适配器注册表](https://github.com/rockbenben/juflow/blob/main/backend/app/adapters/registry.py)、[网页抓取基类](https://github.com/rockbenben/juflow/blob/main/backend/app/adapters/scraper_base.py)。适合借鉴接口边界和组件职责，不需要引入 JuFlow 全量服务/Docker 架构。

## 数据源验证记录

所有记录于 2026-12-06 17:07–17:09（Asia/Shanghai）执行；样本包装文件同时保留 UTC 时间、HTTP 状态、请求 URL/参数、相关请求头、响应头及原始响应 body。UTF-8 JSON 使用 `ensure_ascii=False` 保存。

### 东方财富个股公告

请求：`GET https://np-anotice-stock.eastmoney.com/api/security/ann`，参数包括 `sr=-1`、`page_size=10`、`page_index=1`、`ann_type=A`、`client_source=web`、`stock_list=<代码>`。

| 代码 | HTTP | 返回 | 主要字段 |
| --- | ---: | ---: | --- |
| 600519 贵州茅台 | 200 | 10 条 | `art_code`、`codes[].stock_code`、`codes[].short_name`、`title`、`display_time`、`notice_date`、`columns` |
| 300750 宁德时代 | 200 | 10 条 | 同上 |

首条详情链接按 `https://data.eastmoney.com/notices/detail/<stock_code>/<art_code>.html` 构造，两个样例 URL 的 HEAD 请求均为 HTTP 200。`display_time` 字符串精度到毫秒，`notice_date` 是日期型字段；后续需统一解析为带时区时间，避免将“公告日期”误作精确发布时间。列表接口不返回完整公告正文；应以原站详情/PDF 页面作为来源链接，不应将标题列表称为全文。

### 巨潮资讯公告与证券检索

先调用 `POST https://www.cninfo.com.cn/new/information/topSearch/query`，表单 `keyWord=<代码或名称>&maxNum=10`。四种查询（600519、贵州茅台、300750、宁德时代）HTTP 200，返回匹配证券代码、名称及 `orgId`。本次定位到 600519=`gssh0600519`、300750=`GD165627`；同名港股记录也会出现，后续必须约束 A 股类别及代码，不能仅按中文名称匹配。

公告请求为 `POST https://www.cninfo.com.cn/new/hisAnnouncement/query`，表单包含 `stock=<代码>,<orgId>`、`tabName=fulltext`、`pageSize=10`、`pageNum=1`、`column=sse|szse`、`category=`、`seDate=2025-12-06~2026-12-06`、`isHLtitle=true`。浏览器 UA、CNINFO Referer、`X-Requested-With` 与 form content type 已实测必要/可用。

| 代码 | HTTP | 匹配数 | 本页 | 主要字段 |
| --- | ---: | ---: | ---: | --- |
| 600519 贵州茅台 | 200 | 74 | 10 条 | `secCode`、`secName`、`orgId`、`announcementId`、`announcementTitle`、`announcementTime`（毫秒 epoch）、`adjunctUrl` |
| 300750 宁德时代 | 200 | 254 | 10 条 | 同上 |

有一次采用不准确的组织 ID 请求得到 0 条；根据证券检索接口返回的当前 `orgId` 修正后命中。此例说明组织标识应动态解析或维护可校验映射。`adjunctUrl` 本身为相对路径，拼到 `https://www.cninfo.com.cn/` 得到 404；改用 `https://static.cninfo.com.cn/` 后同一 PDF HEAD 实测 HTTP 200、`application/pdf`。接入时必须使用正确附件主机，并允许附件失效/迁移。

巨潮 `announcementTime` 为毫秒时间戳；按 epoch 转换时先得到 UTC instant，再展示为 `Asia/Shanghai`。不要将本地时区直接附加到 epoch。可从 `announcementTitle`、证券信息和时间构造结构化文章项，`adjunctUrl` 作为原文附件链接；公告列表本身也不含正文文本，如要展示全文需另行解析 PDF，这会增加 PDF 下载、文本提取、编码和授权风险，建议后续阶段再做。

### 东方财富个股新闻检索

请求 `GET https://np-listapi.eastmoney.com/comm/web/getNewsByColumns`。初次漏传 `client` 参数时服务返回 HTTP 200、业务错误 `Required String parameter 'client' is not present`。加上 `client=web` 后业务状态成功，`data.list` 返回 10 条真实新闻，主要字段包括 `title`、`summary`、`showTime`、`uniqueUrl`、`mediaName` 等。

分别传 `keyword=贵州茅台`、`600519`、`宁德时代`、`300750` 的请求均成功，但首批标题/摘要完全相同，且每批 10 条的标题和摘要均未包含对应查询词。因此接口连通，但**关键词过滤未生效/该接口不支持此查询参数**。本次不推荐将此接口用作个股新闻源。站点搜索页 `so.eastmoney.com/news/s?keyword=...` 初始 HTML 为客户端加载壳，无法从静态页面直接得到新闻列表；后续可继续追踪其实际搜索 API，但在完成命中率验证前不可作为已通过源。

## 网络依赖与使用限制

- 本地脚本可只使用 Python 标准库 `urllib`、`json`、`sqlite3`、`hashlib`、`html`、`re`，不必增加 PyPI 运行依赖。前述项目 FastAPI 依赖仍保持不变。HTTP 需要外网 DNS/TLS 出站到 `np-anotice-stock.eastmoney.com`、`np-listapi.eastmoney.com`、`www.cninfo.com.cn` 和 `static.cninfo.com.cn`；有代理时应由环境变量配置，不能硬编码环境地址。
- 当前测试网络直连成功；这不代表学校服务器也可访问。开发阶段应在目标本地网络验证 DNS、HTTPS 和连接超时。后端应配置 connect/read timeout、有限重试（仅对幂等 GET/查询 POST）、请求节流、错误分类和来源状态，不应因外部源失败伪造文章或阻塞 Mock 行情 API。
- 两个公告源都只提供有限页的元数据列表；文章正文需要外链打开或额外抓取。没有确认官方 API Key/额度机制，亦未确认抓取、缓存、公开展示及再分发授权。不要把“无需登录即可访问”解释为允许商业/公开转载；仅存必要调试样例，限制请求频率，页面标清来源、发布时间和原文链接。
- 真实响应样本位于 `research/a_share_intel/samples/`，每个 JSON 文件包含原始 `raw_response_body`，用于本地字段映射与解析调试，不应被当作产品缓存或公开数据仓库。

## 建议的数据模型和后续实施顺序

1. 新增独立场外信息模块，不改当前行情 DataAdapter 契约。定义 `ArticleItem`：`source`、`stock_code`、`title`、`raw_content`、`clean_content`、`url`、`published_at`、`content_hash`、`fetched_at`。列表阶段正文可为空；应区分摘要和正文，避免把摘要复制冒充正文。
2. 首先实现 `CNINFOAnnouncementAdapter`，查询证券映射后取公告元数据；同时做 `EastmoneyAnnouncementAdapter` 作为并行候选/交叉核对。适配器统一 timeout、User-Agent/Referer、分页和解析错误，返回同一模型。新闻适配器暂缓，直到个股关键词搜索实测通过。
3. 第一版清洗只处理真实拿到的文本：HTML 转文本、实体解码、空白规范、常见免责声明模板剔除；保留 `raw_content` 原文不覆写。时间按时区规范化，股票代码规范为 6 位数字。清洗不能改写标题含义，也不要将公告 PDF 摘要伪装成全文。
4. 使用 SQLite 保存文章及原始/清洗字段，`content_hash = SHA256(stock_code|normalized_title|published_date)` 建唯一索引，并用 `INSERT OR IGNORE` 幂等写入。需要注意标题变更/同标题不同附件冲突；可另存 `source_item_id`（公告 `announcementId`/东方财富 `art_code`）并建立来源级唯一约束。保留 `fetched_at` 和失败日志的脱敏摘要，避免存入请求密钥或 Cookie。
5. 后续 API 可采用指导书的 `POST /api/intel/fetch` 与 `GET /api/intel` 思路，但需限制输入、分页、抓取频率和最大响应量。UI 本阶段不动；接入前先用独立脚本完成抓取→清洗→SQLite 连续运行两次新增数为 0 的验证，再单独评估前端展示和安全渲染。
6. 若从上市公告扩展到 PDF 正文，另行验证 CNINFO PDF 下载链接、文本提取质量、附件大小限制和授权；不要在本次范围内抓取或长期保存整份公告文件。

## 本阶段未验证事项

- 东方财富新闻搜索 API 的正确参数/接口及个股新闻命中结果。
- 两家数据源的正式 SLA、频率上限、长期可用性，以及抓取、持久缓存、公开展示、转载/再分发许可。
- 学校服务器的外网连通性、代理可达性及部署行为；本次完全未连接服务器。
- 新闻/公告全文抓取和正文抽取、清洗效果、数据库幂等实测、任何前端功能。
- 服务条款和 robots.txt 的法律/策略解释；正式公开展示前需按平台最新政策再次核对。

本次没有运行现有项目回归测试，因为未修改应用代码；验证范围是上述公开数据源的真实网络请求及响应结构。样本文件名见 `research/a_share_intel/samples/`。

## 第二阶段：后端流水线实现及真实验证（2026-12-07）

在 `feature/a-share-intel` 增加独立 `backend/app/intel/` 模块，保留行情 DataAdapter、现有 Mock 逻辑与 UI。实现统一 `SourceAdapter` 协议及 `CNINFOAdapter`，按股票代码/公司名解析证券、查询公告、限制每次最多 10 条、至少 350ms 请求间隔、设置超时并限制 PDF 最大 20 MiB。新增 pypdf 提取、保留原始文本/清洗文本、基础公告分类、失败状态、SQLite 持久化、来源+公告编号唯一约束和失败记录重试。API 为 `POST /api/intel/fetch`、`GET /api/intel`；抓取结果包括候选总数、新增、重复、失败计数。

真实网络测试通过 FastAPI TestClient 触发实际 CNINFO 请求并下载 PDF，数据库位于本地忽略路径 `research/a_share_intel/samples/live_validation_final.sqlite3`，原始/清洗数据快照位于同目录 `live_validation_final.json`；两者不会提交到仓库。每只股票只取 3 条，避免批量采集：

| 查询 | 命中证券 | 抓取总数 | 新增 | 重复 | 失败 |
|---|---|---:|---:|---:|---:|
| 600519 | 贵州茅台 | 3 | 3 | 0 | 0 |
| 300750 | 宁德时代 | 3 | 3 | 0 | 0 |
| 五粮液 | 000858 | 3 | 3 | 0 | 0 |

再次抓取 600519 的同一页返回 3 条重复、0 新增、0 失败；`GET /api/intel?query=600519` 返回已持久化记录。首条茅台公告状态 `extracted`，提取文本 1082 字符，清洗文本 1078 字符，没有 Unicode 替代字符。清洗只移除孤立页码、归一化全角字符和空白/标点；详细真实文本对比留在上述本地忽略 JSON 样本，不进入公开文档。

回归：`python -m pytest backend/tests -q` 为 18 passed；`python scripts/smoke.py` 通过，原行情健康、静态页面、报价和历史接口仍正常。真实测试发现当前测试 PDF 有可抽取文本；扫描件/无文字 PDF 会记录 `empty_text`，解析/下载失败保留 `parse_status` 且不生成正文。当前仍未确认巨潮公开展示/缓存授权、正式 SLA/频率上限；学校服务器网络与代理未测，尚未进行 UI 展示或部署。
