# Pulse · 股市脉搏

Pulse 是前后端分离的中文股票行情与场外信息课程项目：FastAPI + 原生 JavaScript、SQLite 和本地 Lightweight Charts，无前端构建步骤。

- **v1.2.0（第三次作业正式归档）** 基于 `feature/market-dashboard`，正式入口默认只查看真实沪深A股历史日线。数据来自腾讯证券，公告来自巨潮资讯。详见[第三次作业验收](MARKET_DASHBOARD_ACCEPTANCE.md)、[行情口径与数据来源](docs/market-dashboard.md)和[学校服务器操作步骤](docs/market-deployment.md)。GitHub发布不代表已部署至学校服务器，也不代表数据内容公开展示授权已获确认。
- **v1.1.0**：第二次课程作业的历史基线，真实巨潮公告采集、清洗、SQLite 去重入库、前端对照和可选相关性排序。
- **v1.0.0**：第一次课程 Mock 稳定版，原标签和代码保留供回滚。
- **feature/a-share-intel**：保留本次开发历史；`feature/real-data` 独立保存，未合并。
- [原学校网站地址](http://bupt.ibyteai.com:22988/) 沿用不变。本次未向服务器部署，不能把该网址当作新版已经上线的证据。
正式页面只显示真实沪深A股不复权历史日线，真实源失败时显示同证券缓存或不可用状态。Mock仅保留在显式测试模式，候选标签仅说明文本关联，不代表市场影响或投资建议。

## 第三次作业快速体验

1. 启动下方服务，打开 [本地行情看板](http://127.0.0.1:8000/#market)。默认展示贵州茅台真实日线。搜索000858或五粮液，按名称命中多条时选择深交所股票。点击「＋ 自选」后可以从「我的自选」复访。旧Mock页面只在 `MARKET_MODE=test` 时通过 `/demo?demo=1` 提供。
2. 鼠标悬停看三图读数，滚轮缩放，按住横拖。图表上方切换“行情走势 / 对比沪深300”。两条累计收益曲线从共同起点0%计算，摘要随1月、3月、半年、1年和全部区间更新。可切换 MA、BOLL、MACD/RSI、公告和放量标记。周月线重算指标，CSV 导出当前周期加载的全部记录。
3. 点击日 K 查看当日行情和附近公告。点击公告进入事件复盘，图表锁定关联交易日，右侧显示分类、原文片段、T日表现和T+1/3/5/10事后收益。点击「返回全部公告」退出，再查看下方完整原文与清洗对照。橙箭头表示成交量达到前20日均量两倍。所有事件关系只说明时间相邻，不表示因果。
4. 行情标题下默认只显示真实来源、收盘日期和不复权口径。展开「数据详情」可查获取时间、网络/缓存状态、当前北京时间、原始来源及单位口径。请求失败并使用旧缓存时页面会直接提示；空库失败可重试。上游为网页接口，可能限流或改变格式。

## 本地启动（本分支推荐入口）

需要 Python 3.10+。默认 `MARKET_MODE=real`，不需要 Node、Docker、数据库服务或真实行情 API Key。沿用 backend/requirements.txt 中的 httpx，未增加运行期 Python 依赖。图表库 5.0.9 已随源码保存，浏览器需支持现代 JS、Canvas 和 AbortSignal.any。在仓库根目录创建全新虚拟环境；不要复用别人的虚拟环境目录。

Windows PowerShell：

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
$env:MARKET_DB = Join-Path (Get-Location) '.run/data/market.sqlite3'
$env:A_SHARE_INTEL_DB = Join-Path (Get-Location) '.run/data/stock_intel.sqlite3'
$env:MARKET_MODE = 'real'
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

Linux/macOS：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
export MARKET_DB="$PWD/.run/data/market.sqlite3"
export A_SHARE_INTEL_DB="$PWD/.run/data/stock_intel.sqlite3"
export MARKET_MODE=real
bash scripts/start.sh
```

若从Windows导出压缩包到Linux，请保持脚本LF换行：本轮`git -c core.autocrlf=false archive --format=tar --output=release.tar HEAD`验证可用；默认Windows归档配置曾将脚本导出为CRLF，导致Bash退出。也可以直接运行`.venv/bin/python -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000`。源码脚本本身是LF，本轮未改启动代码。

打开 [http://127.0.0.1:8000/](http://127.0.0.1:8000/)；FastAPI 同时提供前端静态文件及 REST API，数据与前端源码仍分离。默认监听回环地址，Ctrl+C停止。行情库与资讯库分开，MARKET_DB 默认 backend/data/market.sqlite3。首次使用自动建库建表，无需导入真实样本或手工建表。空库能正常打开首页、行情和信息查询。

`A_SHARE_INTEL_DB`不设时默认`backend/data/a_share_intel.sqlite3`；推荐使用上述`.run/`路径，将数据库、日志及可能的SQLite附属文件一起留在Git忽略目录。`.env.example`仅是变量说明，程序**不会自动读取`.env`**，须使用当前终端环境变量或经审查的服务配置。

**暂不要使用5173开发代理完成场外信息采集**：现有`scripts/dev_frontend.py`只实现GET，POST获取返回501；15秒代理超时也不适合长PDF批次。正式行情统一从真实日线接口读取；旧Mock查询只在独立测试进程可用，场外信息验收统一从8000同源入口进行。

## 功能与从空库复现 CP1–CP3

1. 正式入口只查询真实沪深A股。旧Mock行情用于自动化测试，启动测试服务时显式设置 `MARKET_MODE=test`，然后打开 `/demo?demo=1`。
2. 在顶部搜索证券代码或名称，选择带市场和交易所的候选。系统先展示本地已采集资讯，再自动检查巨潮近180天公告，即使本地已有少量记录也会更新。相同证券和数据窗5分钟内会命中本地检查缓存；手动“更新该证券公告”会强制检查。北交所可用`BJ920002`，港股可用`HK00700`或`00700.HK`；旧新三板代码如`NEEQ430047`会按巨潮公告返回的现行`secCode`归一到北交所证券。
3. 每页最多10条；来源有更多公告时点击“加载更多”按巨潮分页继续读取，列表默认按发布时间排序。下载/解析PDF可能需数秒至数十秒；更新过程中已有资讯仍会显示。开发验收统计仍在折叠区域。
4. 选中一条，查看标题、来源、发布时间、原文链接与原始/清洗文本对照；时间缺失/低质量正文有明确状态，不造正文。原始HTML只作纯文本展示。
5. 普通关键词（如公告标题词）只检索本地已采集内容；证券代码/名称搜索会调用巨潮证券候选并按需采集公告。空输入不会触发查询；全部入库记录只在折叠的开发验收入口显式打开。沪深、北交所及港股完成小批量真实端到端验收；巨潮对新三板旧代码返回的是当前北交所`secCode`，独立新三板公告覆盖尚未证实。不能据此宣称各市场全量覆盖。历史代码/别名按巨潮公告证券字段归一，多候选时由用户选择市场、交易所和代码。

这些操作需要本地网络能够访问腾讯证券和巨潮域名。无网络时可查询已有真实缓存和已入库公告，空缓存的行情显示不可用，不能生成模拟价格。接口详情：[docs/api-contract.md](docs/api-contract.md)。

最小API复现（另开PowerShell，服务保持运行）：

```powershell
$first = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/intel/fetch -ContentType 'application/json; charset=utf-8' -Body '{"query":"600519","limit":10}'
$first | Select-Object total,new,duplicate,failed
$second = Invoke-RestMethod -Method Post -Uri http://127.0.0.1:8000/api/intel/fetch -ContentType 'application/json; charset=utf-8' -Body '{"query":"600519","limit":10}'
$second | Select-Object total,new,duplicate,failed
$result = Invoke-RestMethod 'http://127.0.0.1:8000/api/intel?query=600519'
$result.total
$result.items[0] | Select-Object stock_code,title,source,published_at,published_raw,time_precision
$result.items | Select-Object title,published_at,url,raw_content | Format-List
```

最后一行会在你自己的终端显示10条记录及原始正文，仅限本地验收，不要将输出公开。指导书的`python adapter.py 600519`是示例入口，本项目使用上述既有REST入口，没有同名根目录脚本。

`raw_content`、`clean_content`和原文链接在`$result.items[0]`中，可在本地核对；不要把完整JSON、PDF或正文输出加入公开仓库。原始/清洗文本、来源编号及内容哈希保存在SQLite；同编号新增正文保留版本，不做复杂语义合并。

## 测试与已有证据

在所创建的虚拟环境内安装开发依赖，Windows将`python`替换为`.\.venv\Scripts\python.exe`，Linux/macOS用`.venv/bin/python`：

```bash
python -m pip install -r backend/requirements-dev.txt
python -m pip check
python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q
python scripts/smoke.py
```

本轮最终本机回归为80项 Python 测试通过（含原58项）；另有2项公告日期映射测试通过。WSL Ubuntu空库启动、真实贵州茅台与五粮液日线和公告幂等采集通过。`python tests/real_mode_e2e.py http://127.0.0.1:8000` 覆盖正式页面无Mock与失败不回退；`tests/watchlist_e2e.py` 验证证券列表不受配置接口故障阻塞，`tests/market_final_ux_e2e.py` 验证历史价格、异常放量文字、返回最新及资源缓存更新；`python tests/e2e.py http://127.0.0.1:8000` 需要另起 `MARKET_MODE=test` 的测试服务。有关学校服务器和授权的未验证项见[验收报告](MARKET_DASHBOARD_ACCEPTANCE.md)。若已装Node，可运行`npm --prefix frontend run check`，不是网页启动必需条件。浏览器测试需要Chromium，先启动本地服务：

```bash
python -m playwright install chromium
python tests/e2e.py http://127.0.0.1:8000
node --test tests/events.test.mjs
python tests/real_mode_e2e.py http://127.0.0.1:8000
python tests/watchlist_e2e.py http://127.0.0.1:8000
python tests/market_final_ux_e2e.py http://127.0.0.1:8000
python tests/dashboard_e2e.py http://127.0.0.1:8000
```

公开仓库不含受限正文、截图、PDF、数据库或研究快照，因此以下脚本不是新clone的一键复现入口：

- `scripts/accept_intel_backend.py`：含旧私有样本哈希保护检查；需要原研究数据。
- `tests/intel_e2e.py`：需要真实历史HTML/坏PDF存档作异常状态测试。
- `tests/intel_ui_states.py`：需要上次真实CP3测试库。
- `research/*`离线实验：依赖私有样本；缺失时明确失败，不生成替代数据。

新clone请按上节手动从空库跑真实CP1–CP3。不要为通过脚本而下载未经许可的数据包或编造存档。历史实际结果见[后端验收](COURSE_INTEL_BACKEND_ACCEPTANCE.md)、[CP3验收](COURSE_INTEL_CP3_ACCEPTANCE.md)；发布前审查见[审查报告](RELEASE_READINESS_REVIEW.md)，多市场适配与本次真实小批验收见[多市场验收](MARKET_EXPANSION_ACCEPTANCE.md)。

## 结构、授权与版本

```text
backend/    FastAPI、巨潮/JuFlow采集、分来源清洗、SQLite和测试
frontend/   原生ES模块、样式、本地图表库和旧版SVG图表（不需要构建）
scripts/    本地启动、smoke和显式联网验收工具
research/   历史研究代码/报告；private子目录不发布
docs/       API、架构、启动/部署与回滚说明
```

JuFlow MIT源码、固定版本和本地改动说明保存在`backend/app/intel/vendor/juflow/`；目前按证券动态获取的来源为巨潮，JuFlow限定链接采集仅保留后端和研究用途。源码许可不等于网站内容转载许可。**公开正文展示及长期缓存许可尚未确认，API没有身份认证**；真实数据库、PDF、截图和原始实验响应不提交公开仓库。手动增量部署命令及回滚见[docs/manual-deployment.md](docs/manual-deployment.md)，旧预案[docs/deployment.md](docs/deployment.md)保留历史背景。

`feature/real-data`仍独立，Alpha Vantage真实行情授权问题不属于本次作业，不合并该分支。`v1.0.0`保留；第二次作业代码已合并main并发布`v1.1.0`，不表示服务器或内容授权已通过。最终四项验收、局限和本地截图路径见[FINAL_COURSE_ACCEPTANCE.md](FINAL_COURSE_ACCEPTANCE.md)。
