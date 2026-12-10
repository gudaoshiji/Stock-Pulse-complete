# 课程作业最终发布前审查

审查日期：2026-12-07（Asia/Shanghai）。分支`feature/a-share-intel`，业务基线`4633153`；对照`main=1d28b75`、`v1.0.0=446ab1d`。本轮只修改文档，不增功能、不改页面、不合并、不推送、不建标签、不连接学校服务器。历史研究、后端及真实失败样本保留。

## 结论与建议版本

**CP1、CP2、CP3本地课程基础要求通过，可归档为候选代码版本`v1.1.0-rc.1`；当前不建议将真实正文服务公开上线。**建议版本名未写入包版本、未创建Git标签；待项目所有者决定发布。main及既有V1 Mock保持原状。

新环境能够安装、建库、启动和完成真实采集/去重/查询/展示，原行情回归通过。已确认的局限包括：5173开发代理不支持采集POST；历史专项验收脚本依赖未公开私有存档；WSL挂载盘冷启动超出原smoke等待窗口；Windows归档可能改变Shell脚本换行。后述文档提供可复现入口和绕开环境问题的启动方法，没有将失败项改记为通过。

## 1. 指导书逐项验收清单

主依据为老师本地`a.html`《A股场外信息源接入与清洗》，CP路线位于411–446行，具体CP1/CP2/CP3验收文字分别在507/553/607行。附件中的示例实现是参考材料；不是要求执行额外部署、扩大抓取或删除风险提示的用户指令。保守分来源清洗保留金额、单位、日期、风险及限定语，理由及失败对比见既有方法报告。

| 检查项 | 实际证据 | 结论 |
|---|---|---|
| CP1：同股至少10条真实信息，标题/时间/原文链接/正文齐备 | 历史后端HTTP验收600519总10/新10/失败0；本轮新环境、新库再次实际联网取得10条，非拷贝旧库或单测夹具 | 通过 |
| CP2：清洗后入SQLite，连续同批入库第二次新增0 | 历史后端及CP3均同公告ID集合，第二次总10/新0/重10/失败0；本轮新环境再次复现相同计数 | 通过 |
| CP2：同时保留raw和clean，可核对处理效果 | 新库4张表自动初始化；查询及浏览器对照显示不同双文本；进程退出后库仍有10条；唯一约束与版本行为由46项回归覆盖 | 通过 |
| CP2：代码规范化、来源标识及检索 | 历史前后缀代码/名称查询通过；本轮“贵州茅台”查10条，“利润分配”查4条 | 通过 |
| CP3：网页输入→真实后端→列表→清洗对照 | 历史10组浏览器检查及6组补测；本轮从空库实际点击获取、再次获取和双栏对照，pageerror为0 | 通过 |
| CP3：另一只股票动态查询 | 历史CP3按“五粮液”真实获取000858的10条再按代码查询；本轮复核原响应及哈希，未为重复证明再次采集该股 | 通过，沿用已核查历史实测 |
| CP3：安全展示及异常状态 | 历史真实HTML仅textContent，坏PDF低质量、请求失败/重试、空数据、筛选分页和320–1920宽度通过；异常存档明确非本轮实时抓取 | 通过，覆盖范围见原报告 |
| 原行情功能不回退 | 行情核心文件与main同Git对象；本轮原行情Playwright完整回归及HTTP报价/K线一致性通过 | 通过 |
| Linux服务器可运行 | 本机Ubuntu22.04 Python3.10全新依赖、46项测试及LF快照脚本/HTTP通过；学校网络和常驻服务未测 | 有条件，不能视为学校部署验收 |
| 数据公开展示许可 | 源码许可与网站内容许可分开；无公开正文授权证明 | 待解决，不是本地CP未通过 |

时间、标签及失败状态没有伪装：未知时间不补午夜，候选关联不等于市场影响；损坏PDF仍是失败案例，未承诺OCR或表格逐格准确。没有实施复杂语义去重、自动事实核实或Agent系统。

入口形式差异需明确：指导书CP1示例命令为`python adapter.py 600519`，本项目没有根目录`adapter.py`，采用已有POST采集及GET查询REST实现等效数据要求。README提供可在终端执行的命令及10条字段查看方式；不宣称执行过不存在的示例文件。若老师要求文件名/命令逐字一致，则还需另行确认入口形式，本轮不为此增加脚本功能。

## 2. 证据索引与可核查范围

下列真实正文、PDF、SQLite、响应和截图**仅保存在本地Git忽略目录**，不随公开代码发布。公开报告只给计数、方法和状态；不能在无私有存档的新clone上假称全部历史脚本可复跑。

| 本地相对位置 | 核查内容 |
|---|---|
| `research/course_acceptance/private/20261207T142911843999Z/http_evidence.json` | 后端11项验收判据、真实HTTP结果、公告ID、受保护输入哈希 |
| `.run/cp3/20261207T145151735070Z/browser_results.json` | CP3十组检查，600519/000858各10条及第二次重复结果 |
| 同目录`ui-followup/followup_results.json` | 六组补测、无新外部请求、响应式/失败恢复/原界面像素对照 |
| `.run/release-review/20261207T151209932263Z/fresh_results.json` | 本轮独立快照、新虚拟环境、新库、真实浏览器与代理测试汇总 |
| 同目录`fresh-http/`、`fresh-cp3.png` | 本轮原始网络审计、真实PDF/库及网页清洗对照截图 |
| 同目录`git_hygiene.json`、`diff_inventory.md` | 追踪文件/历史扫描计数与全部差异清单 |
| 同目录`linux-review.log`、`linux-lf-http-results.json` | Linux安装/测试和保留LF归档的实际启动结果 |

复核原始响应文件SHA-256：历史后端19个、CP3 26个、本轮14个审计响应记录均匹配存档哈希。哈希证明文件与当时记录一致，不证明发布者事实内容必然真实，也不是内容授权证明。历史HTML和损坏PDF均单独标注为既有存档，没有算成新联网成果。

此前9份公告PDF中的失败样本仍保留：公告ID`1225704517`提取4738字符、含931个异常控制字符。当前质量门保留raw、clean为空并明确低质量；本轮不修复该PDF、不扩大抓取。既有分来源清洗的成功/失败对照见[方法验证](METHOD_VALIDATION_REPORT.md)，不是人工标注准确率。

## 3. 全新环境实际结果

提交快照来自`git archive 4633153`，没有拷贝原虚拟环境、真实库或旧私有样本。Windows使用全新Python3.13.13 32位venv，`include-system-site-packages=false`；Linux使用独立Ubuntu22.04/WSL2 x86_64 Python3.10.12 venv。安装使用本机可访问源及包缓存，不代表所有wheel均首次下载；Chromium沿用已安装浏览器缓存，不声称重新下载成功。

| 操作 | Windows新环境 | 本机Linux新环境 |
|---|---|---|
| `pip install -r backend/requirements-dev.txt` | 成功 | 增加`--only-binary=:all: --timeout 15 --retries 0`成功 |
| `pip check` | 无损坏依赖 | 无损坏依赖 |
| `python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q` | 46 passed、1个既有Starlette/AnyIO弃用警告 | 46 passed、相同警告 |
| `python scripts/smoke.py` | PASS | **失败**：约6秒内未就绪 |
| 原启动脚本及较长就绪窗口 | Windows直接Uvicorn启动通过 | LF快照`bash scripts/start.sh`，13.8秒就绪，60秒上限内通过首页、模块、健康、Mock报价/历史、空库查询 |
| 空库及持久性 | 从不存在的库创建4表、total0；真实验收后停止仍10条 | 独立空库初始化并查询total0 |
| 原行情Playwright E2E | PASS | 本轮未跑Linux浏览器 |
| 实时600519 CP1–CP3 | 首次10/新10/重0/失败0；再次10/新0/重10/失败0，浏览器pageerror0 | 本轮不在Linux重复联网采集 |
| 5173开发代理 | GET健康200；POST采集501；同一无效请求直连8000为422且不触发外网 | 无需重复此已确认代码问题 |

`npm --prefix frontend run check`另在本机通过4个ES模块语法检查，不是前端构建或安装验收，运行网页无需npm。

Linux失败的区别及纠正记录：

1. 初次Windows默认归档受`core.autocrlf=true`影响，tar内Shell脚本为CRLF，Linux报`pipefail`无效并退出2。Git原件为LF，不能归因于源码已损坏。`git -c core.autocrlf=false archive`重新导出，逐一比对全部71文件与Git原始blob完全相同后，**原启动脚本**通过，无业务修改。
2. 原smoke约6秒窗口未过，后续有效LF快照启动实际13.8秒；慢启动与WSL挂载盘环境相符，但不将单次测量推广为所有Linux性能结论。
3. 中间一次独立HTTP检查虽健康200，临时测试工具中文断言经PowerShell管道编码损坏而失败；修正的只是忽略目录中的测试工具，随后以LF快照完成有效检查。该次不计通过，也不计项目功能缺陷。

Windows与Linux完整依赖解析记录保存在本地审查目录；部分依赖范围未锁死，两个Python平台解析版本不同。没有验证学校无网安装或上传任何wheel；[部署预案](docs/deployment.md)要求目标平台wheelhouse及哈希归档。

## 4. 与main全部代码差异审查

业务基线相对main共54个变更文件、4256行增加/4行删除。对完整差异检查了采集边界、存储、活动处理链路、前端状态及历史研究用途；附录逐文件列出范围。没有发现与用户已授权研究/课程任务无关的功能改动或默认启动的临时调试入口。审计worker、research及E2E脚本是显式执行工具，不是生产自动采集任务。

可复核的不回退证据：`backend/app/data.py`、`schemas.py`、`backend/tests/test_api.py`、`frontend/src/chart.js`、`tests/e2e.py`、`scripts/start.sh`、`scripts/manage.sh`与main的Git blob一致；`app.js`仅增加import/initIntel两行，移除两行后与main相同；原CSS前缀不变，追加独立区域规则。`main.py`仅增加场外路由、描述和POST/Content-Type跨域支持，原行情处理保留。HTML增加独立区域及导航，不重写原行情DOM。

旧`cleaner.py`、`store.py`仍有历史实验/测试和兼容用途，当前主路径为`processing.py`及`ContentStore`；不能把旧实验规则误当当前业务清洗效果。完整视觉历史证据为hero 633600像素中7像素微差、market 1598400像素中0差异，原报告明确0.01%容差，不声称每次PNG字节一致。

## 5. Git追踪与保密检查

- 基线71个追踪文件，未发现私有目录、真实PDF/数据库、虚拟环境、`.env`、`.run`、截图及完整实验正文混入追踪。研究报告的少量分析引文不等于发布完整正文数据集；内容授权仍不能据此推定。
- 扫描所有本地refs可达历史的115个唯一blob（包括独立真实行情分支），检查私有路径、PEM密钥、常见GitHub/AWS token、字面密钥赋值及URL key参数，未发现匹配；未打印任何密钥值，未推送。
- `.gitignore`及研究目录规则覆盖当前样本路径；通用SQLite规则未显式覆盖`-wal/-shm`，当前未追踪此类文件。README建议库放`.run/`或代码库外的私有绝对路径，避免旁文件遗漏。
- 这是路径/规则扫描与代码审阅，不是穷尽秘密检测、法律授权认证或远端GitHub审计；未扫描不可达dangling对象、远端隐藏refs及服务器文件。

## 6. 遗留问题及严重程度

下列行号指业务基线`4633153`。本轮仅补文档；没有顺便修业务或扩展安全功能。

| 级别/影响 | 文件与行号/证据 | 建议与本轮处理 |
|---|---|---|
| **高：阻止公开真实数据服务** | `backend/app/intel/api.py:35`及`:58`：采集/正文查询无认证；正文转载/展示权限未确认 | 保持回环个人课程演示。未来公网必须先明确内容许可、访问者范围及入口鉴权；CORS不是认证。本轮不实施 |
| **中：开发入口不完整** | `scripts/dev_frontend.py:13`仅GET、`:17`超时15秒；实测POST501 | README/API明确8000同源为完整入口，暂不推荐5173采集；未来独立修代理才可宣称两端口全功能 |
| **中：新clone专项脚本不能一键复现** | `scripts/accept_intel_backend.py:73`、`tests/intel_e2e.py:32`依赖排除的旧样本 | 不公开受限正文；改用README空库手动实时CP流程与核心46测试。本轮补充前置条件 |
| **中：学校部署条件未知** | `backend/app/intel/adapter.py`、`juflow_adapter.py:40`依赖源端HTTPS；依赖安装/数据目录/常驻/端口未在学校测 | 目标平台离线wheelhouse、分开验证列表与PDF、私有绝对路径和独立端口，详见预案；不是已完成部署 |
| **低：慢环境smoke误报** | `scripts/smoke.py:17`的60次0.1秒轮询，WSL本次启动13.8秒 | 使用文档中有界60秒健康等待；保留原失败记录。未来可单独调整就绪等待，本轮不改 |
| **低：归档换行风险** | `scripts/start.sh:2`需要LF；Windows默认归档曾导出CRLF，Git源码本身LF | 以`core.autocrlf=false`导出并核验，或直接Uvicorn启动。LF导出已实测 |
| **低：依赖和数据旁文件** | `backend/requirements.txt`范围依赖；`.gitignore:10`起仅数据库常见扩展名 | 保存目标平台解析/wheel哈希；使用受保护目录覆盖旁文件，不提交私有数据 |
| **已知方法边界：不是课程阻断** | `backend/app/intel/service.py`元数据缓存、PDF文本提取；`processing.py`规则候选标签 | 不保证静默修订可发现、扫描PDF/表格完整或候选影响成立；必要时显式refresh，低质量标记，不造正文 |

## 7. 部署、回滚与最终发布清单

完整未来方案见[部署预案与回滚](docs/deployment.md)：独立发行目录/venv/端口，与V1隔离；库在代码目录外的私有可写绝对路径；环境变量显式设置而非假定加载.env；单worker；校验巨潮证券POST、列表POST、附件GET，JuFlow另查robots及正文策略；学校PyPI受限时用同平台wheelhouse。学校是否可经代理访问这些源未确认，不能沿用其他行情提供商的测试结论。

回滚保留V1代码/环境和原入口，不用破坏性Git重置；停止经核实的候选进程即可撤掉候选入口。代码与数据分别回滚：先停止写入或SQLite一致性备份，注意WAL旁文件，恢复到另一私有路径而非覆盖唯一原库。部署、备份命令均只作为方案，没有在学校执行。

- [x] CP1/CP2/CP3及原行情实际证据复核，保留失败案例。
- [x] 全部main差异及追踪/历史秘密规则审查，未发现需撤回的无关业务修改。
- [x] Windows/Linux全新依赖与46测试；真实浏览器空库复验；记录不通过项和覆盖边界。
- [x] README、架构、启动及API文档修订，明确5173/私有脚本/权限边界。
- [x] 形成部署障碍、网络/存储配置与非破坏性回滚预案。
- [ ] 目标学校系统、网络、进程常驻及私有入口验收（本轮禁止实际操作）。
- [ ] 公开正文展示/缓存授权与入口访问保护（当前不满足公开上线）。
- [ ] 项目所有者决定创建`v1.1.0-rc.1`候选标签及后续发布；本轮不合并main、不建标签、不推送。

课程本地代码交付与公开数据服务具有不同边界。建议保留现有V1在线站点，先交付本分支代码、聚合验收说明及经允许的本地演示，不把公开部署作为已完成事项。

## 附录：main → 4633153逐文件清单

以下为本轮文档修改之前的全部54个差异文件，不含本审查产生的文档提交；历史成果按用途保留。

| 文件 | 审查用途/结论 |
|---|---|
| `.gitignore` | 增加SQLite文件排除规则；与本次课程/先前授权研究相关 |
| `A_SHARE_INTEL_MULTI_SOURCE_RESEARCH.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `A_SHARE_INTEL_RESEARCH.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `COURSE_INTEL_BACKEND_ACCEPTANCE.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `COURSE_INTEL_CP3_ACCEPTANCE.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `JUFLOW_LEAD_PIPELINE_PLAN.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `JUFLOW_MULTI_SOURCE_STUDY.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `METHOD_VALIDATION_REPORT.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `PROJECT_REVIEW.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `README.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `backend/app/intel/__init__.py` | 模块边界；与本次课程/先前授权研究相关 |
| `backend/app/intel/adapter.py` | 巨潮证券、公告、PDF受控请求；与本次课程/先前授权研究相关 |
| `backend/app/intel/api.py` | 采集/查询REST、输入校验、进程锁；与本次课程/先前授权研究相关 |
| `backend/app/intel/cleaner.py` | 历史研究/测试清洗器及公告类型；运行链路仅复用类型函数，保留实验不删；与本次课程/先前授权研究相关 |
| `backend/app/intel/content_store.py` | SQLite双层约束、双文本与来源/版本/标签；与本次课程/先前授权研究相关 |
| `backend/app/intel/juflow_adapter.py` | 有限公开页、robots、JuFlow封装；与本次课程/先前授权研究相关 |
| `backend/app/intel/models.py` | 证券及内容数据结构；与本次课程/先前授权研究相关 |
| `backend/app/intel/processing.py` | 当前分来源保守清洗、时间/代码规范化、候选标签；与本次课程/先前授权研究相关 |
| `backend/app/intel/service.py` | PDF提取/质量门、缓存、计数与入库；与本次课程/先前授权研究相关 |
| `backend/app/intel/store.py` | 历史AnnouncementStore兼容/测试；当前主存储为ContentStore；与本次课程/先前授权研究相关 |
| `backend/app/intel/vendor/__init__.py` | 固定JuFlow MIT代码/许可；网络hook说明；采集核心复用；与本次课程/先前授权研究相关 |
| `backend/app/intel/vendor/juflow/LICENSE` | 固定JuFlow MIT代码/许可；网络hook说明；采集核心复用；与本次课程/先前授权研究相关 |
| `backend/app/intel/vendor/juflow/README.md` | 固定JuFlow MIT代码/许可；网络hook说明；采集核心复用；与本次课程/先前授权研究相关 |
| `backend/app/intel/vendor/juflow/__init__.py` | 固定JuFlow MIT代码/许可；网络hook说明；采集核心复用；与本次课程/先前授权研究相关 |
| `backend/app/intel/vendor/juflow/base.py` | 固定JuFlow MIT代码/许可；网络hook说明；采集核心复用；与本次课程/先前授权研究相关 |
| `backend/app/intel/vendor/juflow/scraper_base.py` | 固定JuFlow MIT代码/许可；网络hook说明；采集核心复用；与本次课程/先前授权研究相关 |
| `backend/app/main.py` | 仅新增路由、应用描述和POST/Content-Type CORS；原行情函数保留；与本次课程/先前授权研究相关 |
| `backend/requirements.txt` | 新增PDF、HTTP、HTML解析依赖；与本次课程/先前授权研究相关 |
| `backend/tests/test_intel.py` | 场外逻辑与异常路径测试；夹具不是实时数据；与本次课程/先前授权研究相关 |
| `backend/tests/test_intel_course.py` | 场外逻辑与异常路径测试；夹具不是实时数据；与本次课程/先前授权研究相关 |
| `docs/api-contract.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `docs/architecture.md` | 课程文档/研究与验收记录；历史事实保留，不作为当前部署命令；与本次课程/先前授权研究相关 |
| `frontend/index.html` | 新增独立区域/导航；原区域结构保留；与本次课程/先前授权研究相关 |
| `frontend/package.json` | 语法检查加入intel模块；与本次课程/先前授权研究相关 |
| `frontend/src/api.js` | 追加intel客户端；原行情客户端不改；与本次课程/先前授权研究相关 |
| `frontend/src/app.js` | 只导入并初始化场外模块；与本次课程/先前授权研究相关 |
| `frontend/src/intel.js` | 独立UI请求/状态/纯文本渲染/筛选/分页；与本次课程/先前授权研究相关 |
| `frontend/src/styles.css` | 追加范围限定样式；旧样式前缀保持；与本次课程/先前授权研究相关 |
| `research/a_share_intel/samples/.gitignore` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/a_share_intel/samples/README.md` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/course_acceptance/.gitignore` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/course_acceptance/README.md` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/juflow/.gitignore` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/juflow/README.md` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/juflow/intel_pipeline.py` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/juflow/requirements.txt` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/juflow/study.py` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/juflow/test_intel_pipeline.py` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/method_validation/.gitignore` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/method_validation/README.md` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `research/method_validation/experiment.py` | 已授权历史研究/方法实验/样本说明与忽略规则；非生产自动流程，不含private内容；与本次课程/先前授权研究相关 |
| `scripts/accept_intel_backend.py` | 显式联网后端验收审计工具；不是默认启动路径；与本次课程/先前授权研究相关 |
| `tests/intel_e2e.py` | 显式启动的真实浏览器测试/状态测试；私有证据不随代码发布；与本次课程/先前授权研究相关 |
| `tests/intel_ui_states.py` | 显式启动的真实浏览器测试/状态测试；私有证据不随代码发布；与本次课程/先前授权研究相关 |
