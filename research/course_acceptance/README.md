# 本地课程后端验收证据

`private/`整目录Git忽略，保存真实公告PDF、巨潮JSON原始响应、公开文章HTML、HTTP请求/响应与SQLite。不得强制添加到公开仓库，也不应上传课程在线站点。

2026-12-07实际验收运行：`private/20261207T142911843999Z/`。入口命令：`python -X utf8 scripts/accept_intel_backend.py`。脚本每次建独立目录/数据库，不删旧库、不调用部署服务器、不使用Mock替代场外信息；外部请求有真实证据文件和哈希。只有显式执行才联网，默认回归不运行此脚本。

- `http_evidence.json`：本机真实Uvicorn REST请求、状态码、完整响应和检查结果。
- `external_calls.jsonl`：实际外部请求URL/表单、状态、字节数、哈希及响应文件名；含11个真实PDF下载。
- `acceptance.sqlite3`：12条内容（茅台10、五粮液1、有知有行1），原始与清洗内容及来源追踪。
- `*.body`、`*.pdf`：原始公开响应/附件。JuFlow文本响应先严格UTF-8解码后再编码保存，日志显式标记此表示；未下载图片。

服务停止后已另起进程核对数据持久化；原先13条研究样本及旧PDF失败样本不变。聚合结论见根目录`COURSE_INTEL_BACKEND_ACCEPTANCE.md`，公开文档不含第三方正文。
