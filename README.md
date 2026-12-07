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
- 独立后端实验 API 可抓取巨潮资讯 A 股公告 PDF，提取并保存原始/清洗文本；它不改变现有行情 UI，行情仍全部为教学 Mock。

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
- 场外公告抓取及查询接口说明见 [REST API 契约](docs/api-contract.md)，支持 `POST /api/intel/fetch` 与 `GET /api/intel`。首次抓取会访问巨潮资讯并下载最多 10 个公告 PDF；请控制使用频率。数据库默认为本地 `backend/data/a_share_intel.sqlite3`，可通过 `A_SHARE_INTEL_DB` 修改。公告数据未取得公开转载授权时不要公开发布。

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
