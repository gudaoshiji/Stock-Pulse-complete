## 2026-12-17 第三次作业本地复核

当前开发分支 feature/market-dashboard，起点 v1.1.0。实际执行 python -m pytest -q、python -m pip check、node --test tests/events.test.mjs、npm --prefix frontend run check、python tests/e2e.py http://127.0.0.1:18317、python tests/dashboard_e2e.py http://127.0.0.1:18317。76项 Python 和2项JS测试通过，旧行情演示与新看板 Chromium 回归通过。实测对比沪深300共同0%起点、贵州茅台12月14日公告事件T+3和12月17日行情。真实数据范围、模拟故障、Linux检查与限制见[本地验收](MARKET_DASHBOARD_ACCEPTANCE.md)。未推送、合并或接触学校服务器。

# 项目自审记录（本地生成版）

当前状态请先读末尾2026-12-07“最终发布前审查”及`RELEASE_READINESS_REVIEW.md`。本文件前部是早期环境的历史记录，其中浏览器未验证、无数据库等表述不代表当前分支状态。

## 已实现

| 项目 | 实现位置 |
|---|---|
| 中文首页、导航、查询表单 | frontend/index.html、frontend/src/styles.css |
| 真实 HTTP 请求、搜索联想、查询竞争处理 | frontend/src/api.js、frontend/src/app.js |
| 报价、OHLCV、图表缩放拖动、悬停 | frontend/src/app.js、frontend/src/chart.js |
| 主题、涨跌配色、本地偏好 | frontend/src/app.js、frontend/src/styles.css |
| 热门卡片及迷你图 | frontend/src/app.js 的 initWatchlist、miniChart |
| 健康、搜索、报价、历史接口 | backend/app/main.py |
| 确定性模拟行情、聚合逻辑 | backend/app/data.py |
| 响应模型 | backend/app/schemas.py |
| 本地/服务器启动、管理及开发代理 | scripts/start.sh、scripts/manage.sh、scripts/dev_frontend.py |

## 实际验证结果

当前容器 Python 3.13.5、Node 22.16.0。以下为本次实际执行，不代表学校服务器结果。

| 命令 | 结果 |
|---|---|
| python -m pytest backend/tests -q | 13 passed：健康、搜索、8 个标的全周期数据一致性、非法参数、别名、静态文件 |
| npm --prefix frontend run check | 通过三个 ES 模块语法检查 |
| python scripts/smoke.py | 通过；实际启动 Uvicorn，首页、静态 JS、健康、报价、历史请求均 HTTP 200，并校验 NVDA 数据一致性 |
| Chromium / Playwright | 当前环境访问本地测试 URL 返回 net::ERR_BLOCKED_BY_ADMINISTRATOR；未完成浏览器交互、截图或响应式验证 |

后端测试覆盖文件 backend/tests/test_api.py。真实 HTTP 测试覆盖 scripts/smoke.py。浏览器端到端脚本 tests/e2e.py 已编写，需在本机重新执行；其中的断言不代表已经通过。未验证 Linux 后台服务在学校服务器退出 SSH 后持续运行。

## 决策与局限

- 原技术方案 React/Vite/Tailwind/Lightweight Charts 因 npm 仓库访问未成功，改用原生 JavaScript/CSS/SVG，满足框架不限及前后端 HTTP 分离原则；无 TypeScript 或 React 构建，不能声称通过其类型检查或构建测试。
- 当前仅模拟数据，真实行情适配器尚未实现。固定模拟样本日、简化交易日历；未知代码返回提示。行情区固定暗黑，主题切换适用于品牌和热门行情区。
- 当前界面以约定的 Apple 风格设计原则实现，未进行实际视觉截图比对或浏览器验收。自研 SVG 图表不是 Lightweight Charts；不承诺金融终端级性能或完整可访问性。
- Swagger UI 默认 CDN 在离线网络可能不可用，原始 OpenAPI JSON 可独立访问。
- 学校 Web 端口和外部访问方式未确认，未上传 GitHub、未登录学校服务器、未部署，不提供虚假在线链接。
- 按用户要求暂不生成一页纸学术报告。

## 下一步

Codex 打开项目后优先运行本地服务与 Playwright，修复实际 UI/交互问题；根据老师服务器约束验证部署，最后依据实际测试结果编写报告。

## 2026-12-07：JuFlow 多源数据研究（后续范围以用户最新指令为准）

当前只在 `feature/a-share-intel` 做数据研究，暂停前端、PDF 单项修复和任何部署。此前后端提交 `2a65f35` 与质量研究 `ac4e9d1` 保留；`backend/`、`frontend/` 无修改。

实际执行 `python -X utf8 research/juflow/study.py`，默认离线复核本地真实样本，得到 13 条记录（9 条既有公告文本、2 条既有新闻摘要、2 篇新公开页面正文）。新正文使用固定 JuFlow 原始 fetch 基类加明确标注的研究配置；不是宣称所有原版金融适配器可用。已保存 1 条原 PDF 损坏失败案例及跨来源清洗误删限定语案例，详细聚合结论见 `JUFLOW_MULTI_SOURCE_STUDY.md`。

`python -m pytest backend/tests -q` 实测 18 passed（1 个 Starlette/AnyIO 弃用警告）；`python scripts/smoke.py` PASS。没有运行 JuFlow 全项目服务/测试，没有额外进行 UI 验收。所有原始响应、正文对照、源码快照和 JSONL 数据集仅存 Git 忽略目录 `research/juflow/private/`；原公告数据库只读复用且哈希不变。没有扩大公告抓取、合并 main、推送原始数据或访问学校服务器。

## 2026-12-07：面向市场/行业/个股的早期线索研究

目标以最新用户要求为准，详见 `JUFLOW_LEAD_PIPELINE_PLAN.md`。增加离线研究原型 `research/juflow/intel_pipeline.py`，继续复用固定 JuFlow HTML 转换；不改原有后端/前端，不新增网络抓取、不下载图片、不判真假、不执行 Agent。13 个真实文档转为私有统一研究存储：21 条观测、22 个影响对象候选标签、31 个图片引用；字符质量低的公告仍隔离且原库哈希不变。

实际执行 `python -X utf8 research/juflow/intel_pipeline.py`：在新建私有临时库首次写入 13 条，第二次新增 0，现有研究库可独立重新打开。默认质量过滤后市场/行业/个股相关文档为 1/2/9；标签仅为来源/词典/链接关联，不证明影响或真伪。来源页面股票链接还出现普通称谓误匹配，保持未解析名称和待核实状态。不同公司回购不能判同事件，最终关系 0 条；语义模型未运行。

`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q` 实测 **25 passed**（既有后端18项+研究规则7项，1个既有弃用警告）；`python scripts/smoke.py` **PASS**。单测夹具是规则验证，不计入真实研究样本。私有结果、原文、媒体 URL 和 SQLite 均在既有忽略目录，不公开提交。

## 2026-12-07：13条样本的独立方法验证

基于`fb965b3`保留原有代码，实验单独位于`research/method_validation/`，报告为`METHOD_VALIDATION_REPORT.md`。`python -X utf8 research/method_validation/experiment.py`实际生成13条逐条来源/时间/清洗/分类证据、6组去重文本对和66组可读不同文档配对；新网络请求0、新采集记录0，保护输入哈希一致。6组去重包含真实重复、真实源内时点/增量段落、真实不同发行人及明确标注的受控变体，不作为6条独立新增样本，也不作为准确率。

基础与分来源清洗对比保留坏PDF；发现旧PDF清洗器跨源删除社交限定语的真实失败；分离@用户名造成“可能”词频下降的告警可由删除日志解释。逐条复核来自AI助理文本/代码证据判读，没有人工金标准和P/R/F1。原始结果存本轮`private/`并被Git忽略。`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q`复跑25 passed（1个既有弃用警告），业务/前端/JuFlow原型未改、不集成、不部署、不合并main。

## 2026-12-07：课程基础后端实现与真实HTTP验收

基于`6c64256`及指导书收敛后端：复用巨潮与JuFlow MIT抓取核心、分来源保守清洗、代码和时间规范化、来源编号/内容哈希双层约束、raw/clean SQLite、证据多标签和REST查询。旧研究代码/数据与失败案例保留；前端未改、不合并main、不操作学校服务器。完整验收结论在`COURSE_INTEL_BACKEND_ACCEPTANCE.md`；CP1/CP2及本阶段后端通过，CP3前端和展示截图本轮未做。

实际`python -X utf8 scripts/accept_intel_backend.py`通过本机Uvicorn HTTP对外请求：600519首次总10/新10/重0/失败0，立即再抓同ID集合总10/新0/重10/失败0（第二次正文缓存命中、仍请求实时列表）；代码前后缀/名称查10条，利润分配关键词命中4条，动态查询五粮液000858采1条，JuFlow有知有行公开文章采1篇。共6个巨潮JSON请求、11份PDF、2个JuFlow策略/正文请求，私有原件/哈希/HTTP响应在`research/course_acceptance/private/20261207T142911843999Z/`。独立进程重开验收库确认12条内容、双文本齐全、唯一约束存在；原研究输入哈希保持不变。

实际`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q`为46 passed（1个既有弃用警告）；`python scripts/smoke.py` PASS；`npm --prefix frontend run check` PASS。没有把单测夹具、离线原响应回放或缓存称作新增实时资讯，也没有声称PDF表格全正确或标签影响已证实。真实数据不提交，JuFlow代码含MIT许可和本地改动说明；本次仅本机课程验收，不公开转载内容。

## 2026-12-07：CP3前端集成及真实浏览器验收

基于`6394103`，仅追加独立场外信息区域及导航、API客户端/ES模块、范围限定CSS、测试与文档。后端代码和研究样本保留。支持代码/公司名/关键词查询、主动获取公告、最近获取计数、来源/候选对象/时间筛选、分页、原始与清洗纯文本对照、低质量/空/失败/重试，沿用原深浅色风格。原始HTML仅用textContent，不创建正文HTML节点。

实际`python -X utf8 tests/intel_e2e.py`使用本机审计后端新库：从浏览器按600519首次获取10、新10/失败0，立即同批再获取新0/重复10/失败0；按五粮液获取000858的10条并按代码查询。20个真实PDF下载+6个巨潮JSON请求，另2条旧真实HTML/坏PDF存档仅作显示异常覆盖，不假称联网新采。全部10组检查（含已有完整行情浏览器E2E）通过，pageerror为0，唯一控制台error来自故意断网测试。截图/请求/SQLite在Git忽略的`.run/cp3/20261207T145151735070Z/`。

本地`tests/intel_ui_states.py`复制真实库只做GET和故意中断POST，不新增外部采集；22条分页、行业/空大盘筛选、错误恢复、信息故障不影响NVDA行情、320至1920响应式、390热门导航均通过。视觉基线固定`6394103`的静态文件，真实数据仍走本地后端；一次hero截图7像素微差被明确记录，测试改为解码逐像素及0.01%容差，而非伪称每次PNG哈希相同。详细最终结果在`ui-followup/followup_results.json`。

`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q`实测46 passed（1个既有弃用警告），`npm --prefix frontend run check`4模块通过。完整修改清单与验收证据见`COURSE_INTEL_CP3_ACCEPTANCE.md`。未部署、未合并main、未提交真实正文/截图，不声称授权通过或所有移动浏览器已验证。

## 2026-12-07：最终发布前审查（基线4633153）

本轮只完善文档，不修改backend/frontend/scripts/tests等业务文件，不连接学校、不合并main、不推送、不建标签。结论及完整54文件main差异清单在`RELEASE_READINESS_REVIEW.md`；建议候选版本`v1.1.0-rc.1`，本地CP1–CP3通过，公开正文服务暂不可发布。README、API、架构及部署预案已同步，历史研究和坏PDF样本保留。

实际从`git archive 4633153`导出独立源码，在新Windows Python3.13.13 32位venv安装`backend/requirements-dev.txt`，`pip check`通过；`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q`为46 passed、1个既有弃用警告；`python scripts/smoke.py`及原行情`tests/e2e.py`通过。没有复制原venv/真实库/旧样本，Chromium复用本机已安装缓存。新库启动total0，浏览器真实获取600519总10/新10/失败0，再次总10/新0/重10/失败0，raw/clean可对照，pageerror0；名称查10、利润分配查4，停止后数据库仍10条。

本机WSL Ubuntu22.04 x86_64 Python3.10.12另建venv，`pip install --only-binary=:all: --timeout 15 --retries 0 -r backend/requirements-dev.txt`、`pip check`及同样46测试通过。原smoke约6秒就绪窗口失败，不记通过。Windows默认归档将Shell脚本变CRLF造成一次启动退出2，但Git原件LF；用`git -c core.autocrlf=false archive`重导并核验LF后，原`bash scripts/start.sh`约13.8秒就绪，60秒窗口内健康、首页、场外模块、Mock报价/历史、空库查询通过。一次临时独立检查因测试工具中文编码断言失败，已纠正工具并重验，未归因于项目源码。未做Linux浏览器/真实采集或学校测试。

实测5173 GET健康200、POST采集501，直连8000同一无效空query为422且无外部采集；文档已明确完整入口用8000，代理代码未修。历史专项验收工具需要未公开存档，新clone应执行README空库实时CP流程；不能为让脚本通过而提交受限正文。`npm --prefix frontend run check`本轮4模块通过。

基线71追踪文件无私有路径/PDF/数据库/venv/env；所有本地refs的115个唯一可达blob做路径及常见密钥规则扫描，无匹配，不代表穷尽或远端审计。历史后端19、CP3 26及本轮14个原响应记录的SHA256与存档匹配。审查日志、依赖解析、真实原件、SQLite和截图均在忽略目录`.run/release-review/20261207T151209932263Z/`。API无认证、正文授权未确认、学校出口/路径/离线依赖/常驻未知，部署和回滚只形成预案，没有执行。

## 2026-12-08：试玩反馈后的搜索/实时获取文案调整

按用户范围仅调整场外信息UI：按钮命名为“搜索”和“实时获取”，移除冗余刷新按钮；空输入搜索仍展示本地全库分页总览，清楚提示当前本地筛选范围不是全市场实时信息；未采集代码搜索为空时提示可用“实时获取”。未修改后端或行情UI。`tests/intel_e2e.py`和`tests/intel_ui_states.py`同步状态文案并检查按钮/范围提示。

实际验证：`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q`为46 passed、1既有弃用警告；`npm --prefix frontend run check`通过；`python tests/e2e.py http://127.0.0.1:8000`原行情Playwright回归通过；`python tests/intel_ui_states.py .run/cp3/20261207T145151735070Z`通过6组，未进行外部采集；手动浏览器核对空查询提示、未采集601318空结果及采集入口、新采集宁德时代3条展示，通过且pageerror0。视觉基线hero/market分别0/633600与0/1598400像素差。测试运行时不需要业务源码以外的新数据源。

## 2026-12-08：巨潮多市场与数据库安全迁移

启动前先把未提交的试玩交互改动保存到`ebe2fe2`，原试玩SQLite33条、CP3 SQLite22条用backup API另存忽略目录；两份原文件SHA复核未变。市场扩展以`MARKET_EXPANSION_ACCEPTANCE.md`为准。

实际代码将市场身份贯穿Security/IntelContent、CNINFO解析、历史码别名、market-aware哈希/来源主键/观测/标签、SQLite自动备份迁移、API market参数和前端筛选。`SH600519`、`SZ002594`、`BJ920002`、`00700.HK`真实首批各取2条并按公司名复抓为0新增/2重复；诺思兰德430047真实公告secCode为920047，同组织ID且公告ID一致，按当前BSE身份归一并保留430047别名。来源列表真实PDF抽取和清洗成功；比亚迪2条之一质量门低质，raw保留/clean为空。当前空库正式API E2E首批10条，新10/重复0；后续页面主动获取在数据库已有相同批次时新增0/重复10、失败8（低质量正文状态），UI展示和市场标识通过。

**新三板边界**：额外探测多组83/87/43旧码，公告`secCode`均映射到920xxx北交所代码，CNINFO的`neeq/third`参数为0；当前独立`CN_NEEQ`真实入库为0。系统支持已验证历史码到现行BSE身份的安全解析及别名查询，但不宣称已验证当前新三板公告覆盖。没有为弥补来源空缺接入其他网站。

数据库迁移实测用旧库副本、逐行比较id/代码/标题/raw/clean一致、SQLite完整性ok、自动bak存在；原文件不变。`python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q`为50 passed（1既有弃用警告）；前端4模块语法通过；`tests/intel_ui_states.py`6组通过，原行情`tests/e2e.py`通过，市场E2E浏览器错误0。原始正文/PDF只留在.gitignore目录并有本机截图，不随提交。


## 2026-12-10 第二次作业最终整理

本轮不新增业务功能。`python -m pytest -q`实测58 passed；`python -m pip check`通过；三个前端模块语法检查通过。`python research/final_course_acceptance.py`从新空库真实获取600519共10条、重抓新增0重复10，并验证raw/clean、关键词、本地相关性排序和桌面/移动端布局。该脚本调用的`tests/e2e.py`也通过。完整结果和真实截图位置见[FINAL_COURSE_ACCEPTANCE.md](FINAL_COURSE_ACCEPTANCE.md)。

用户要求自行部署后停止SSH操作；未在服务器安装/上传/切换服务。`docs/manual-deployment.md`提供基于历史`.venv`和`manage.sh`的预检、旁路升级与回滚命令；历史未确认的服务器绝对目录和监听端口不会编造。代码发布不等于在线部署完成，公开正文许可仍未确认。
