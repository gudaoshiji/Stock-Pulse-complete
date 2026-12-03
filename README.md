# Pulse · 股市脉搏

中文股票行情查询与可视化网站，面向 Vibe Coding 课程。采用 Apple 风格的简洁品牌首页与暗黑金融行情区。默认使用固定样本日期的教学模拟行情，也可选择后端真实数据源。真实源免费额度、覆盖和延迟有限，不提供实时交易数据或投资建议。

## 快速启动（Windows PowerShell）

解压项目后，在项目根目录打开终端。需要 Python 3.10+；推荐 3.11–3.13。无需 Node.js 即可运行网页。

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

浏览器访问 http://127.0.0.1:8000 。按 Ctrl+C 停止。若没有 `py`，可用 `python` 创建虚拟环境。

## 快速启动（Linux/macOS）

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
bash scripts/start.sh
```

同样访问 http://127.0.0.1:8000 。该模式由 FastAPI 托管独立前端目录，统一 HTTP 入口；不需要前端构建、外部 CDN 或数据库。

## 独立前后端开发模式

保持上述后端运行，再打开另一个终端运行：

```powershell
.\.venv\Scripts\python.exe scripts/dev_frontend.py
```

Linux/macOS 使用 `.venv/bin/python scripts/dev_frontend.py`。访问 http://127.0.0.1:5173 。前端服务代理 `/api/` 到独立后端进程（默认 8000）。可通过 `FRONTEND_PORT` 与 `BACKEND_URL` 环境变量修改。开发和生产均使用真实 HTTP/JSON 请求，前端没有硬编码报价。

## 真实行情（Alpha Vantage）

默认模式仍为 Mock。点击行情区右上角的金色来源徽标，可在模拟与真实来源间切换，原页面布局保持不变。真实模式调用后端 Alpha Vantage 适配器；接口契约保持不变，并通过 `is_mock` 标记来源。真实模式输入联想只查本地目录，按回车/点击查询后才用 `SYMBOL_SEARCH` 搜索目录外标的，减少每个输入前缀消耗一次额度。已验证本地代码和空查询走本地目录。搜索结果仅在本次服务进程保留。适配器使用免费套餐的紧凑日线响应构造报价和历史，统一时间戳及收盘价；真实模式会禁用分时按钮并显示提示。5D/1M 使用日 K，1Y 使用周 K。该免费接口不是实时行情。没有供应商提供的成交额、PE 或市值时显示为空，不用模拟值补齐。

PowerShell 本地配置方式如下。在项目根目录运行，API Key 会以隐藏输入方式读取，并仅存在当前 PowerShell 进程环境中，不写入项目文件：

```powershell
$secureKey = Read-Host "Alpha Vantage API Key" -AsSecureString
$keyPointer = [Runtime.InteropServices.Marshal]::SecureStringToBSTR($secureKey)
try { $env:ALPHA_VANTAGE_API_KEY = [Runtime.InteropServices.Marshal]::PtrToStringBSTR($keyPointer) }
finally { [Runtime.InteropServices.Marshal]::ZeroFreeBSTR($keyPointer) }
$env:MARKET_DATA_MODE = "real"
& ..\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 18085
```

输入不会回显，Key 只进入当前 PowerShell 和后端子进程环境，不要把它放进 URL、命令参数、聊天或日志。验证报价和 1D 日线末收一致：

```powershell
$q = Invoke-RestMethod "http://127.0.0.1:18085/api/v1/stocks/AAPL/quote?mode=real"
$h = Invoke-RestMethod "http://127.0.0.1:18085/api/v1/stocks/AAPL/history?range=1D&mode=real"
$q | Select-Object symbol, data_source, is_mock, as_of, price
$h.points[-1] | Select-Object time, close
Invoke-RestMethod "http://127.0.0.1:18085/api/v1/market-data/stats" | ConvertTo-Json -Depth 4
```

`data_source=alpha_vantage` 且 `is_mock=False` 才代表正式 Key 的上游响应。`ALPHA_VANTAGE_API_KEY` 未设置时真实模式应明确报错，Mock 模式仍可独立使用。

完整行情需要申请个人免费 API Key。在 [Alpha Vantage 免费 Key 页面](https://www.alphavantage.co/support/#api-key) 填写姓名、邮箱和用途，可选择 Student / Educator；申请后把 Key 配置在运行服务的环境变量 `ALPHA_VANTAGE_API_KEY` 中，不要提交到仓库。官方页面称多数数据免费额度为每天 25 次，已验证的开源或教育项目可申请更高额度；免费 Key 不提供美股实时及 15 分钟延迟行情。官方 `demo` Key 只供接口演示，页面会明确标成“演示样本”并设置 `is_mock=true`，不能当作真实行情。Alpha Vantage [Terms of Service](https://www.alphavantage.co/terms_of_service/) 将向 User 以外的人提供数据访问列为商业用途；学校公开网站使用免费 Key 前，应先取得供应商书面许可。

如果本机不能直接访问供应商，可设置标准 HTTP(S) 代理，例如 PowerShell `$env:MARKET_DATA_PROXY='http://127.0.0.1:17890'` 或 Bash `export MARKET_DATA_PROXY=http://127.0.0.1:17890`。此值只在有对应本地代理进程的机器上有效，不要将 SSH/代理端点写死到项目。其他配置项见 `.env.example`：`MARKET_DATA_TIMEOUT_SECONDS`、`MARKET_DATA_CACHE_TTL_SECONDS`、`MARKET_DATA_STALE_TTL_SECONDS`、`ALPHA_VANTAGE_SYMBOL_MAP`。新增股票映射仅在确认供应商格式、套餐权限和市场覆盖后配置。

真实行情默认只缓存于进程内，日线/周线成功结果默认 6 小时，过期后最多 24 小时可作为 `is_stale` 缓存展示。页面启动不会批量向上游请求热门行情。`GET /api/v1/market-data/stats` 返回当前进程的实际上游请求数、按接口的请求数、内存/磁盘缓存命中、未命中和过期缓存回退；统计不含 Key、完整 URL、查询文本或证券代码。

可在获得行情数据持久化授权后，通过 `MARKET_DATA_PERSIST_CACHE=true` 启用可选 SQLite 缓存；数据库默认位于 `.cache/alpha-vantage.sqlite3`，可用 `MARKET_DATA_CACHE_PATH` 指定位置。缓存仅包含日线/周线 OHLC，不含 API Key，按缓存与过期回退 TTL 清理。`.cache/` 已加入 Git 忽略。Alpha Vantage 当前公开免费许可仅明确个人非商业用途，并将向其他人提供行情访问定义为商业用途；许可未书面确认前，公开网站不要启用真实行情或持久缓存。免费套餐限流时优先展示许可 TTL 内的缓存并标 stale，否则返回明确提示，不回退到 Mock。

## 功能

- 代码、中文名称、拼音搜索与联想；内置苹果、英伟达、特斯拉、微软、腾讯控股、贵州茅台、上证指数、深证成指。
- Mock/真实来源切换；报价、涨跌幅、关键指标、样本/交易日期；面积图/K线/成交量，模拟分时及真实源日线/周线周期；悬停/轻触、缩放、拖动、重置。
- 中文首页、浅色/深色品牌主题（行情区固定深色）、红涨绿跌/绿涨红跌切换、快捷查询和热门行情卡片。
- 加载、无匹配、非法代码、网络失败与重试；查询取消和序列号防止旧请求覆盖新数据。

## 测试

安装测试依赖后执行：

```bash
python -m pip install -r backend/requirements-dev.txt
python -m pytest backend/tests -q
python scripts/smoke.py
```

以上请使用虚拟环境中的 Python。若安装了 Node.js，可执行 `npm --prefix frontend run check`（仅语法检查，无需 npm install）。浏览器测试：

```bash
python -m playwright install chromium
# 另一个终端先启动服务
python tests/e2e.py http://127.0.0.1:8000
```

可设置 `CHROMIUM_PATH` 使用已安装的 Chromium；`SCREENSHOT_DIR` 可保存截图。测试执行记录及未验证内容见 PROJECT_REVIEW.md。

## 部署与文档

参见 [部署说明](docs/deployment.md)、[架构](docs/architecture.md)、[接口契约](docs/api-contract.md)、[课程要求](docs/requirements.md)。OpenAPI 原始 JSON 在 `/openapi.json`（无需联网）；FastAPI 默认 `/docs` 的 Swagger UI 使用外部 CDN，离线时可能无法渲染。

技术说明：原设计建议 React/Vite/Tailwind/Lightweight Charts，本项目使用无运行时 npm 依赖的原生 ES Modules、CSS、SVG，保留独立 frontend/backend 结构。真实源处于 V2 本地开发阶段，免费额度、市场覆盖和公开展示许可有限。学校服务器当前部署的是 V1 Mock 版本，本地此分支的真实行情功能未部署。
