# 早期金融信息线索研究与统一管线方案

研究日期：2026-12-07

分支：`feature/a-share-intel`
前置记录：[JuFlow 多源研究](JUFLOW_MULTI_SOURCE_STUDY.md)、[A 股多源研究](A_SHARE_INTEL_MULTI_SOURCE_RESEARCH.md)

## 方向调整

场外信息系统的目标调整为：从允许获取的金融社交媒体和正式披露中发现可能影响大盘、行业和个股的早期线索，给后续 Agent 提供可追溯、可检索、带质量边界的材料。系统输出的是“候选线索”和证据，不是投资建议、市场预测或真假裁决。

本次依据用户最新列出的七项课堂重点调整，没有获得新的完整课堂逐字稿或音视频，因此不补写未提供的老师原话或额外验收要求。

JuFlow 适合复用订阅适配器、统一 `ArticleItem`、RSS/RSSHub/HTML 抓取和文章级指纹；它不提供 A 股代码搜索，也不替代巨潮的法定披露核实。巨潮保留为正式披露来源：可用来核对证券主体、公告编号、发布时间和原文附件，但不能把公告核实扩展成对社交媒体观点的事实背书。

## 已验证事实、待验证假设和实施方案

### 已验证事实

- 固定 JuFlow 提供 14 个平台适配器，其中金融相关的雪球、东方财富股吧、集思录、淘股吧、同花顺、韭圈儿、有知有行主要是用户/博主主页订阅；没有直接按股票代码检索的通用方法。
- 在遵守当前本地策略记录、无 Cookie、无登录、无 RSSHub 绕过的条件下，已通过 JuFlow 的原始 `ScraperBaseAdapter.fetch()` 加研究配置获得淘股吧 1 篇公开帖和有知有行 1 篇公开文章。两份页面均有真实 HTTP 200 响应、原始字节哈希、来源链接和本地采集时间。
- 复用此前真实样本后，离线数据集含 13 个内容文档、21 条观测记录：9 条巨潮 PDF 文本、2 条东方财富新闻摘要、2 篇社交媒体正文。样本中有 31 个图片引用，图片没有下载或 OCR。
- 9 条公告中 8 条文本可读，宁德时代 H 股月报 PDF 仍是低质量失败案例：4,738 字符、931 个非空白控制字符、CJK 占比约 1.79%。当前生产数据库没有被改动，质量原型将它标成 `low_quality` 并排除默认检索。
- 两条东方财富新闻在 4 个真实已保存响应中各出现一次，总共 8 条实际响应观测，其中 6 条重复；内容文档只保留 2 个。研究库 21 条观测包含 13 条基准样本登记和上述 8 条响应观测，并非 21 篇独立文章。对同一文档再次写入本地研究 SQLite，新增数为 0，证明观测去重与内容存储幂等路径可运行。
- 真实样本显示 HTML、PDF、社交媒体的噪声不同：淘股吧正文含 31 张图片、381 个链接和 371 个用户主页提及；有知有行有 52 个段落；公告 PDF 可能出现字体映射损坏。

### 待验证假设

- 社交媒体文本可能比正式公告更早出现行业/个股线索，但当前样本没有同一事件的可确认时间序列，不能报告提前量或价格影响。
- 词典命中的“大盘/行业/个股”只表示文本关联候选，不表示因果影响、重要性或真实发生；需要人工标注和跨源核验。
- 文本重复、语义重复和同一事件可以通过哈希、相似度及事件实体组合逐步发现，但当前 13 条样本没有足够标注集来估计准确率、召回率或最佳阈值。
- 图片可能承载图表、盘口截图或关键金额；本阶段只保存图片 URL 和属性，未取得图片保存/转载许可，也没有验证 OCR 价值。
- 发布者身份、文章时间和页面显示的证券名称可能不完整或可变，需保留原始字段和身份状态，不能按主页名称直接建立可信主体。

### 方案边界

- 相关性、可信度、时效性、意图和信息增量都是证据化状态/特征，不是“真/假”字段。
- 未核实的内容统一标记 `pending_verification`，正式公告仅标记“来源披露事实”，不把公司陈述自动变成外部事实。
- 现有前端不接入；本轮原型只写 Git 忽略的本地研究 SQLite/JSONL，后续 API 设计通过评估后再实现。

## 一、来源与订阅采集设计

### 来源层级

统一记录：

`originator`（原始内容形成者）→ `publisher`（页面/平台发布者）→ `distributor`（RSSHub、聚合平台或传播者）→ `fetch_adapter`（JuFlow 适配器）→ `captured_at`（本地抓取时间）。

推荐的证据层级：监管/交易所或上市公司正式披露 > 公司在投资者互动平台的答复 > 有作者和原文链接的媒体/社交文章 > 无身份验证的转载、评论和用户提及。层级是检索和人工复核优先级，不能替代事实核实。

### JuFlow 复用方式

1. 复用 `BaseAdapter`、`ArticleItem`、适配器注册表和 `ScraperBaseAdapter`/RSS 基类；不复制其抓取逻辑。
2. 适配器输出保留 `title`、`url`、`summary`、`content`、`published_at`；若基类把抓取时间填入发布时间，必须另存 `source_published_raw` 并将规范化发布时间置为未知，禁止冒充真实发布时间。
3. 订阅以用户提供的公开主页/频道 URL 为入口，保存 `subscription_id`、平台、UID、适配器类型和策略审查时间。没有个股主页检索时，先采集订阅内容，再做实体关联。
4. RSS/RSSHub 必须校验响应是 XML/Feed、条目数、`bozo`/解析状态、标题/链接、真实时间和登录挑战页。HTML scraper 必须记录选择器版本、命中数和页面哈希；零条是“待排查”，不是健康成功。
5. 每次采集限制证券/订阅数、页面数、并发、字节和请求频率；不读取 Cookie、不绕过登录或验证码、不跟随未审查的推荐链接。数据源规则、robots 和许可快照只作为审查证据，不能解释成转载许可。

### 巨潮核实接口

巨潮记录使用 `announcementId`、`stock_code`、`announcementTime`、公告标题和 PDF 链接，作为正式披露事实索引。社交线索可通过证券代码、公司名称和实体候选与公告建立 `verification_link`，但核实结果分为：

- `matched_official_disclosure`：存在可对应的官方公告，仅说明有一份相关披露；
- `contradictory_or_not_found`：没有对应公告或信息冲突；
- `pending_verification`：名称/时间/主体不足以判断。

“找不到公告”不等于线索为假，因为公司可能尚未披露、信息属于经营传闻或不属于公告范围。

## 二、原始数据与图片边界

原始内容不可覆盖，至少保存：

| 字段 | 用途 |
|---|---|
| `document_id`、`source_item_id` | 平台文章/公告编号；无编号时用 URL+标题哈希并标明推导 |
| `originator`、`publisher`、`distributor`、`fetch_adapter` | 责任主体与传播链分离 |
| `source_url`、`canonical_url`、跳转链 | 回到原文核对 |
| `title`、`raw_html`、`raw_text`、`content_scope` | 区分全文、摘要、PDF 抽取、页面可见文字 |
| `source_published_raw`、`published_at`、`time_precision`、`timezone_basis`、`modified_at` | 不补缺失年份/时区；抓取时间单独保存 |
| `image[]`：URL、原始属性、位置、尺寸、哈希、许可状态、下载/OCR 状态 | 保留图片线索和权限边界 |
| `stock_candidates[]`、`industry_candidates[]`、`market_candidates[]` | 文本关联候选，必须有证据 span 和状态 |
| `quality_status`、`quality_flags`、解析器/清洗器版本 | 低质量文本不能进入默认 Agent 检索 |

图片策略分三级：

1. 默认只保存公开页面中的图片 URL、位置、alt/尺寸和“未下载/权限未确认”状态；不下载二进制。
2. 获得明确允许后再保存小图或缩略图，并记录内容哈希、采集时间、来源和删除期限。
3. OCR/图表解析输出必须另存为 `derived_media_text`，保留原图和 OCR 版本，不把 OCR 数字直接当作公告数字；图表、截图和水印需要人工抽检。

## 三、预处理与早期线索特征

### 通用预处理

- 保留 `raw_html`/原始 PDF 提取结果；清洗版使用可回放版本号，不覆盖原文。
- 安全转纯文本：移除脚本、样式、导航、评论和明确社交提及，但记录移除区间；保留段落、标题、链接关系、金额、日期、单位、百分数、否定、条件和风险声明。
- 统一空白和换行时使用白名单；不把所有单行数字、尾部声明或“风险”模板粗暴删除。之前将 PDF 清洗器套在淘股吧正文时删掉“不构成投资建议”“仅供参考”“盈亏自负”，已作为跨源失败证据。
- PDF 质量门至少检查控制字符率、可打印字符率、替代字形、语言比例、每页密度、空页/重复页眉和正文长度；本次 931 个控制字符的 PDF 仍作为低质量保留。
- 结构化抽取保存原文 span：金额+单位、日期+时间、股票代码、百分比、否定词、条件词、风险短语。转换单位时同时保留原始值和标准值。

### 线索特征（不是真假判断）

| 维度 | 可计算字段 | 当前状态 |
|---|---|---|
| 相关性 | 市场/行业/个股候选、标题命中、正文证据 span、实体映射状态 | 已实现词典候选；未实现实体模型 |
| 可信度 | 来源层级、发布者归因状态、是否有原文、是否存在正式核实、独立来源数量 | 已保存状态；没有数值化真伪分 |
| 时效性 | 原发布时间精度、抓取时刻、延迟小时、修改时间、是否“未来时间冲突” | 已实现；日期不完整则保留未知 |
| 发布意图 | 个人观点、复盘、推广/打赏、预测/计划、不构成建议、风险提示 | 已实现词典证据；不做心理或动机断言 |
| 信息增量 | 与更早同目标文本的字符 n-gram 新增比例、首次出现实体/事件词、引用的已知披露 | 已实现本地历史候选；不代表真正新事实 |
| 质量 | HTML/PDF 类型、原文范围、图片缺口、控制字符、解析状态、清洗差异 | 已实现质量状态和图片未下载标记 |

状态建议使用 `unknown`、`candidate`、`confirmed_by_source`、`contradicted`、`pending_verification`，避免让单一分数掩盖证据缺失。

## 四、去重与事件识别

按以下层级处理，任何合并都保留来源记录：

1. **来源项精确去重**：`platform + source_item_id`；没有 ID 时用规范 URL+标题哈希。重复观测进入 `observations`，只保留一个 `documents` 内容实体。
2. **文本重复**：HTML/PDF 清洗后保留换行规范的文本哈希；完全相同的正文建立 `exact_text` 关系，代表文档选可读、完整、最早已知的一份。
3. **近重复候选**：标题+正文字符 n-gram/Jaccard、段落哈希和相同链接产生 `near_duplicate_candidate`；只建议人工复核，不自动合并。
4. **同一事件候选**：共享发行人/行业/市场目标、事件类型、时间窗口和关键数值时建立 `same_event_candidate`；新闻转载、公司公告和更正公告仍各自保留，关系状态默认为 `pending_review`。
5. **更正/补充链**：识别标题中的更正、补充、修订和公告编号关系；不得以“更新文本”覆盖旧版本。

真正的语义去重后续可在许可允许时，用冻结的中文/多语嵌入模型生成向量，先做候选召回，再比较证券主体、事件日期、关键数值、否定/条件语境；向量接近不能作为同一事实的判据。未获授权的内容不能传给外部模型 API。本轮没有下载模型、生成向量或调用 LLM，语义去重与跨源事件事实识别均为拟实施方案。

当前研究原型对 13 条小样本执行来源观测去重、文本哈希、字符 bigram 相似度和保守事件候选检查。最终样本中没有确认的跨文档同文重复或同事件关系。初始规则曾把两家不同公司的“回购”关联成候选；复核后增加发行人冲突拦截，最终关系数为 0。这是实际反例，证明“共同市场 + 相同事件类型”不能推断同一事件。没有做语义模型，也没有证明跨来源重复识别质量。完全相同文本的代表选择仅有规则单测，真实样本尚无正例；所有原文/来源和最早已知时间仍保留。

## 五、大盘、行业、个股多标签分类

每个文档可有多个 `impact_labels`：

- `scope=market`：宏观政策、指数/市场、系统性风险、资金/流动性；
- `scope=industry`：行业代码/名称、产业链、供需、价格、监管；
- `scope=stock`：证券代码、上市主体、子公司、交易对手和明确公司事件。

标签必须包含 `basis`（来源元数据、明确代码、名称词典、上下文实体、人工确认）、`status`、`evidence_span` 和分类版本。仅标题出现“市场”可作为候选；只有官方证券元数据或人工确认才可进入 Agent 的高置信索引。

本轮样本原型得到：默认质量过滤后 market 1 条、industry 2 条、stock 9 条；放入低质量文本后 stock 为 10 条；一个社交文档同时拥有市场和个股范围。标签由词典、来源代码和来源页面的股票链接生成，不能解释为实际影响测量。完整核对淘股吧正文后发现 10 个不同的 `stockName` 链接文本，因此原型保留 10 个未解析名称候选（使用 `name:` 命名空间），没有凭记忆填入代码，也没有跟随链接联网。其中有一个“好兄弟”这样的普通称谓被页面自动加链，不能认作已确认上市公司。这一真实反例说明来源自带股票链接也需要实体核实；后续必须由证券主表或巨潮解析核对后才能转为代码索引。

初始“包含 A股 → 大盘”规则把公司回购 A 股误判成大盘信息，已在本研究原型中删掉该泛词，只保留明确市场语境的候选词；原有公告业务分类没有改变。这是当前样本可验证的多标签误报控制，不是完整分类准确率评估。

## 六、统一结构化存储

建议后续 SQLite/PostgreSQL 表：

```text
sources(source_id, platform, adapter, originator, publisher, distributor, policy_snapshot, checked_at)
subscriptions(subscription_id, source_id, user_scope, url, uid, active, review_status)
documents(document_id, source_id, source_item_id, title, canonical_url, content_scope,
          raw_text_ref, raw_html_ref, published_raw, published_at, time_precision,
          fetched_at, modified_at, quality_status, verification_status, processing_version)
media(document_id, position, url, hash, alt, rights_status, download_status, ocr_status)
entities(document_id, entity_type, entity_id, surface, basis, status, evidence_start, evidence_end)
events(document_id, event_type, event_key, status, evidence_json)
impact_labels(document_id, scope, target_id, basis, status, evidence_json, classifier_version)
features(document_id, relevance_status, source_level, timeliness_json, intent_json, novelty_json)
observations(observation_id, document_id, captured_at, response_hash, query_context)
relations(left_id, right_id, relation_type, score, status, method)
verification_links(document_id, official_source_id, relation, status, checked_at)
processing_runs(run_id, adapter, parser, cleaner, classifier, limits, counts, errors)
```

Agent 查询只读投影：`market_leads`、`industry_leads`、`stock_leads`。每个投影返回原文链接、来源层级、时间精度、质量状态、待核实状态和证据片段；不直接返回无来源的评分结论。所有写入事务幂等，`observations` 可记录同一文章多次出现，`documents` 不重复。

## 七、实际离线原型与验证结果

代码见 [research/juflow/intel_pipeline.py](research/juflow/intel_pipeline.py)。它加载 SHA-256 固定的 JuFlow 源码，仅读取已有真实样本，不发网络请求、不下载图片、不修改现有公告数据库。

执行 `python -X utf8 research/juflow/intel_pipeline.py` 的实际结果：

| 指标 | 结果 |
|---|---:|
| 内容文档 | 13 |
| 观测记录 | 21 |
| 可用文本 / 低质量文本 | 12 / 1 |
| 图片引用 | 31（全部未下载） |
| market / industry / stock（默认排除低质量） | 1 / 2 / 9（文档数，标签可重叠） |
| 确认的跨文档同文重复 / 最终事件候选关系 | 0 / 0；样本不足，不视为去重准确 |
| 在新建私有临时库首次写入新增 / 已有 | 13 / 0 |
| 同库第二次写入新增 / 已有 | 0 / 13 |
| 新网络请求 / 图片下载 / 真假判定 | 0 / 0 / 0 |

保护输入的公告 SQLite、社交页面原始响应和数据集哈希在执行前后相同。原型还复现了先前失败案例：异常 PDF 被低质量隔离；淘股吧正文的金额/数字 token 在 JuFlow 转换中保留，但套用旧 PDF 清洗器会删除免责声明。两种结果都只是样本级证据。

本轮进一步阅读**既有**有知有行 HTML 的 `article:published_time`，发现元数据为 `2026-03-23`，修改日期为 `2026-12-06`；此前报告只检查可见“3月23日”而标为年份未知。本轮已在新研究数据中以元数据补足日期，但仍保留日精度、不擅自补 00:00、不把修改日期当首次发布。淘股吧年月日时分来自页面，时区按站点中文时间假定为 Asia/Shanghai 并显式记录这一假定；这不代表来源明确给出 UTC offset。

完整输出只保存在 `research/juflow/private/financial_leads.sqlite3`、`financial_leads.jsonl`、`financial_leads_result.json`、`financial_leads_relations.json`。离线查询示例：

```powershell
python -X utf8 research/juflow/intel_pipeline.py --scope market
python -X utf8 research/juflow/intel_pipeline.py --scope industry --target agriculture_livestock
python -X utf8 research/juflow/intel_pipeline.py --scope stock --target 600519
```

这是本地研究 CLI，查询返回待核实、低置信候选时保留原状态；它不是完整 Agent、生产订阅器、语义向量服务或新增 REST API。数据内容不会随代码提交。

独立进程重新打开研究库后，`market` 返回 1 条、`industry/agriculture_livestock` 返回 1 条、`stock/600519` 返回 3 条；每条都带质量和核实状态。库中实际计数为 documents 13、labels 22、media 31、observations 21、relations 0、groups 13。把 371 个已确认的社交提及从分析视图隔离后，原始 HTML/文字仍原样保存；风险限定也通过在真实社交样本中检索“不构成”“盈亏自负”做保留核对。

三个文档可计算“同目标且时间更早”的字符 bigram 差异，其余没有可比历史或被质量门排除；指标不能识别事实增量，也没有被用于筛掉样本。巨潮同一发行人的不同主题公告可能被共同模板拉近，因此模板相似和事件同一性必须分开。12 条 `usable_text` 仅表示当前字符检测未发现异常，不等于事实可靠、图片完整、许可通过或“早期有效信息”。

实际验证：`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q` 为 **25 passed**（既有后端 18 项 + 7 项研究规则测试，1 个既有弃用警告），`python scripts/smoke.py` **PASS**。研究单测包含明确的人工构造夹具，只用于时间精度、避免“股份类别→大盘”误报、不同发行人事件隔离、重复代表选择、图片延迟加载引用、低质量过滤及持久化/参数化查询；不把这些夹具当作真实采集样本或准确率结果。

## 八、局限与下一步

- 13 条样本不是代表性语料；没有同一事件的跨日序列、行情窗口或人工标注，因此不能声称早期预警有效、影响方向正确或分类准确。
- 当前词典只做候选发现；下一步需建立经授权的 100–200 条多源人工标注集，评估实体关联、事件去重、市场/行业/个股多标签 micro/macro-F1、金额/单位 exact match、风险短语召回率和低质量 PDF 检出率。
- 先补 JuFlow 适配器的来源时间、零条/挑战页健康状态、真实链接和 HTML 正文范围，再考虑更多合法社交来源；不通过 RSSHub 绕过雪球或其他平台限制。
- 图片仅记录引用，后续需单独审查下载授权、删除期限、图表 OCR 质量和图片中的个人/账户隐私。
- 巨潮核实只建立“是否存在可对应正式披露”的链接，不替社交文本做事实裁决；冲突、未找到和待核实状态必须展示给 Agent。
- 保持前端和多 Agent 系统后置；完成样本、质量门、人工标签和授权审核后，再设计 REST 查询与 UI 展示。
