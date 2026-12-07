# 简单方法验证实验

独立、离线、只读输入实验。没有前端、业务 API、定时采集、外部模型调用或新运行依赖。以 `fb965b3` 的已有方法和13条本地真实样本为基线，不改写此前代码/数据。

```powershell
python -X utf8 research/method_validation/experiment.py
```

需要此前被忽略的 `research/juflow/private/` 和公告样本，以及现有 `.run/juflow-research-deps/` 依赖目录。缺少原件时直接报错，不生成替代数据。脚本用 `git show fb965b3:<path>` 校验基线算法未改变，并保存输入文件 SHA-256。

结果在本目录 Git 忽略的 `private/`：

- `PER_SAMPLE_RESULTS.md`：13条逐条来源、时间、相关性判读、原始标签及证据 span、清洗前后片段/数值保护检查。
- `per_sample.json`：逐条完整机器可核查结果、清洗文本和转换日志。
- `dedup_cases.json`：6组文本对的完整输入、出处/构造说明、预期依据、阈值法与保护法实测结果。
- `real_pairs.json`：12条可读真实文档的66组文本对结果，未将损坏正文作为语义输入。
- `summary.json`、`input_manifest.json`：聚合结果、边界和输入哈希。

报告见根目录 `METHOD_VALIDATION_REPORT.md`。原始/派生内容都不公开。报告中的判读是 AI 助理依据文本和代码复核，不是人工金标准；D2、D3是受控变体，D4/D5为真实源内段落/覆盖视图对比，不作为额外采集记录。没有无依据地报告准确率、精确率、召回率或F1。
