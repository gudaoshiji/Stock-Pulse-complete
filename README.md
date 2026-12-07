# Pulse · 股市脉搏

Pulse 是一款面向 Vibe Coding 课程的中文股票行情查询与可视化 Web 项目。V1.0 采用前后端分离结构，前端以原生 JavaScript、CSS 和 SVG 实现 Apple 风格品牌首页及暗色行情区，后端使用 FastAPI 提供 REST API。

课程最终交付使用稳定版 `v1.0.0`。所有行情均为后端生成的固定样本教学 Mock 数据，不是实时行情或真实历史行情，不构成投资建议。

## 在线访问

[打开线上课程演示](http://bupt.ibyteai.com:22988/)

## 功能

- 支持美股、港股、A 股和指数示例代码，并可按代码、中文名称或拼音搜索。
- 展示报价、涨跌幅、关键指标及模拟数据时间。
- 提供面积走势、K 线和成交量图，支持 1D、5D、1M、1Y 周期，以及悬停读数、缩放、拖动和重置。
- 支持搜索建议、快捷查询、热门行情卡片、浅色/深色品牌主题及涨跌配色切换。
- 提供加载、无匹配、非法输入、网络失败和重试提示。
- 独立场外信息后端可抓取巨潮A股公告PDF、通过JuFlow核心采集已验证的公开文章，进行分来源清洗、代码/时间规范化、双层去重及SQLite存储。原始/清洗文本、来源追踪与基础多标签均可查询；现有行情UI及Mock模式保持不变。

## 本地启动

需要 Python 3.10 或以上版本。运行网页不需要 Node.js，也无需安装前端构建依赖。

### Windows PowerShell

在项目根目录执行：

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8000
```

访问 http://127.0.0.1:8000 ，按 Ctrl+C 停止服务。

### Linux/macOS

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
bash scripts/start.sh
```

访问 http://127.0.0.1:8000 。默认仅监听本机回环地址。

## 独立前后端开发

先按上述方式启动 FastAPI，再开另一个终端运行前端开发服务：

```powershell
.\.venv\Scripts\python.exe scripts/dev_frontend.py
```

Linux/macOS 使用 `.venv/bin/python scripts/dev_frontend.py`。访问 http://127.0.0.1:5173 。前端静态服务将 `/api/` 请求转发到默认 `http://127.0.0.1:8000` 后端，可用 `FRONTEND_PORT` 和 `BACKEND_URL` 环境变量修改。

## API

- `GET /api/v1/health` 返回服务状态及数据模式。
- `GET /api/v1/stocks/search?q=苹果` 搜索内置示例标的。
- `GET /api/v1/stocks/AAPL/quote` 返回模拟报价。
- `GET /api/v1/stocks/AAPL/history?range=1D` 返回模拟历史 K 线，支持 `1D`、`5D`、`1M`、`1Y`。
- `GET /openapi.json` 返回 OpenAPI 规范，`GET /docs` 打开 Swagger UI。
- 场外信息接口说明见 [REST API 契约](docs/api-contract.md)，支持 `POST /api/intel/fetch` 与 `GET /api/intel`。首次抓取会访问巨潮资讯并下载最多10个公告PDF；请控制使用频率。数据库默认为本地`backend/data/a_share_intel.sqlite3`，可通过`A_SHARE_INTEL_DB`修改。真实内容未获公开转载授权，不用于当前公开课程站点。

后端验收见 [课程场外信息后端验收](COURSE_INTEL_BACKEND_ACCEPTANCE.md)，本地网页闭环见 [CP3前端验收](COURSE_INTEL_CP3_ACCEPTANCE.md)。页面导航“场外信息”支持代码/公司名/关键词查询、主动获取巨潮公告、最近获取统计、来源/候选对象/时间筛选、原始/清洗纯文本对照。关键词搜索已入库内容，“获取最新公告”只接收股票代码或完整公司简称，“刷新列表”不重新下载外部原文。

显式执行以下命令会启动本机临时服务、实际抓取10份茅台公告+1份其他股票公告+1篇公开文章，并把原始证据存入Git忽略目录；普通回归不要反复运行：

```powershell
python scripts/accept_intel_backend.py
```

真实浏览器CP3脚本 `python tests/intel_e2e.py` 需要已安装Playwright Chromium及本地私有真实存档（用于HTML/低质量展示），从页面实时抓取600519和000858各10条。截图/响应保存在`.run/cp3/`，不提交源站内容。普通开发可直接按上述本地启动方式打开原网页，不需要运行验收采集脚本。没有私有存档时脚本明确失败，不生成替代资讯。

## 测试

```bash
python -m pip install -r backend/requirements-dev.txt
python -m pytest backend/tests -q
python scripts/smoke.py
```

若已安装 Node.js，可运行 `npm --prefix frontend run check` 检查前端 JavaScript 语法。Playwright 浏览器测试需先安装 Chromium，再启动本地服务并运行：

```bash
python -m playwright install chromium
python tests/e2e.py http://127.0.0.1:8000
```

## 项目结构

```text
backend/    FastAPI 应用、Pydantic 模型及 API 测试
frontend/   HTML 页面、JavaScript 模块和 CSS
scripts/    本地启动、开发代理、smoke 与进程管理脚本
tests/      Playwright 浏览器端到端测试
docs/       API 契约、架构、课程要求及部署说明
```

## 版本与数据说明

- `main` 和 Git 标签 `v1.0.0` 对应课程最终交付稳定版。
- `feature/real-data` 保留独立开发成果，没有合并至 `main`。
- Alpha Vantage 教育授权申请未获批准，公开展示授权尚未取得，因此此稳定版本不包含真实行情功能。不要在公开站点配置未获许可的真实行情源。
- 在线地址由项目所有者提供。本地验收不访问或修改学校服务器。
