# JuFlow 多源研究工具

此目录只用于研究，不接入 Stock Pulse REST API，不改变后端或前端。JuFlow 多源事实和限制见根目录 `JUFLOW_MULTI_SOURCE_STUDY.md`；早期金融线索管线见 `JUFLOW_LEAD_PIPELINE_PLAN.md`。

## 本地文件

- `study.py`：加载经 SHA-256 核对的 JuFlow 源码，执行有明确标识的研究配置；默认只离线分析。
- `private/`：完整 Git 忽略目录，保存源码快照、站点策略、原始响应、请求元数据、采样计划、数据集及质量评价。禁止强制加入 Git 或上传。
- `private/upstream_manifest.json`：JuFlow 固定版本及各文件哈希；其 MIT 许可保存在 `private/upstream/LICENSE`。MIT 许可适用于源码，不能用于推断源站数据授权。
- `private/adapter_trials.json`：最初的原版适配器/试配请求记录；含真实 301 和摘要空值失败。
- `private/configured_adapter_trials.json`：用原版 `fetch()` 加研究配置完成的两个真实 HTTP 采样结果。
- `private/dataset.jsonl`：13 条本地研究记录（两篇新页面正文、9 条既有公告文本、2 条既有财经新闻摘要）；摘要不是全文，PDF 也可能损坏。
- `private/dataset_summary.json`、`quality_evaluation.json`、`comparisons.md`：聚合指标、按样本质量指标和本地原始/清洗对照。
- `intel_pipeline.py`：离线线索研究原型，生成来源谱系、图片引用、市场/行业/个股候选标签、意图/时效/增量特征、观测去重和事件候选关系。它不判定真假、不发网络请求、不下载图片。
- `private/financial_leads.sqlite3`、`financial_leads.jsonl`、`financial_leads_result.json`：统一研究结构和本轮实际统计。原公告库、原始页面和旧数据集只读复用；图片只有引用，名称/语义/事件候选未核实。

## 复核

当前工作区运行（默认不联网、不抓新数据）：

```powershell
python -X utf8 research/juflow/study.py
python -X utf8 research/juflow/intel_pipeline.py
```

按后续 Agent 的检索粒度验证本地只读投影（还不是 Agent 或 REST API）：

```powershell
python -X utf8 research/juflow/intel_pipeline.py --scope market
python -X utf8 research/juflow/intel_pipeline.py --scope industry --target agriculture_livestock
python -X utf8 research/juflow/intel_pipeline.py --scope stock --target 600519
python -m pytest backend/tests research/juflow/test_intel_pipeline.py -q
```

CLI 查询会把真实内容输出到本地终端；请勿把输出上传公开仓库。默认排除低质量文本，仍会返回带 `pending_verification` 的候选，其文本关联不代表市场影响或事实已核实。

研究依赖安装在被忽略的 `.run/juflow-research-deps/`，没有改应用依赖清单。若需要恢复研究环境：

```powershell
python -m pip install --target .run/juflow-research-deps -r research/juflow/requirements.txt
```

私有快照/采样计划没有发布，只有公开仓库时不能凭空复原真实样本；脚本会缺文件退出，不会生成替代数据。`--collect` 仅供本地重新审查授权、robots 与两条 URL 后显式使用：每次最多两个页面，串行、间隔 2 秒，不跟随跳转、不读取 Cookie、不抓图片/评论分页、不重试。此开关会覆盖本地同名采样文件，普通复核不要添加。

采样预检使用已保存策略快照；若要再采样，必须先刷新策略，而不是把旧快照当作永久许可。robots 放行不等于存储/转载授权。现有页面仅用于本地小样本研究，暂不再采集、公开或用于模型训练/RAG。
