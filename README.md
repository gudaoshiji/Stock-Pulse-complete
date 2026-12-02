# Pulse · 股市脉搏

中文股票行情查询与可视化网站，面向 Vibe Coding 课程。采用 Apple 风格的简洁品牌首页与暗黑金融行情区。数据全部由 FastAPI 后端生成，为固定样本日期的教学模拟行情，不是实时股价，不提供投资建议。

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

## 功能

- 代码、中文名称、拼音搜索与联想；内置苹果、英伟达、特斯拉、微软、腾讯控股、贵州茅台、上证指数、深证成指。
- 报价、涨跌幅、关键指标、模拟样本时间；面积图/K线/成交量，分时、近5日、近1月、近1年；悬停/轻触、缩放、拖动、重置。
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

技术说明：原设计建议 React/Vite/Tailwind/Lightweight Charts，本交付版改用无运行时 npm 依赖的原生 ES Modules、CSS、SVG，保留独立 frontend/backend 结构。原因是当前环境无法获取 npm 依赖；教师允许框架不限。没有真实行情接口、没有论文、没有已部署链接。后续可交给 Codex 迁移或扩展。
