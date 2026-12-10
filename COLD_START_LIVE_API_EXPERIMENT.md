# 空数据库冷启动与巨潮真实 API 对照实验

日期：2026-12-10（Asia/Shanghai）
代码基线：`ea9cb9d`
实验性质：独立端口、独立 SQLite、真实浏览器、真实巨潮请求；未修改业务代码。

## 实验隔离与方法

在线库与断网库均在本次实验目录中新建。SQLite 文件启动前为 0 字节、0 张用户表，`PRAGMA integrity_check=ok`；后端启动只初始化 schema，不插入历史资讯。没有连接 `.run/manual-play-market-v2/stock_intel.sqlite3`，没有使用项目 Mock 资讯或测试夹具。Mock 行情模块仍会显示固定示例报价，但它不参与场外资讯接口，也未写入资讯库。

样本由固定随机种子 `20261210` 从未出现在当前试玩库及先前 70 只覆盖样本的候选池中分层随机抽取，每板块 5 只：沪市主板、深市主板、创业板、科创板，共 20 只。每只都通过浏览器输入代码、选择巨潮返回的证券候选，再触发公告采集，并查看页面列表/详情。采集仅请求接口当前一页，最多 10 条；没有点击“加载更多”。

独立测试服务运行在独立端口，并在运行时记录巨潮请求 URL、POST 参数、HTTP 状态、原始 JSON 中证券候选字段或公告编号/标题/代码/PDF 路径。不读取也不公开 PDF 正文原文。原始 trace、SQLite 与截图均保存在 Git 忽略的 `.run/cold-start-live-api/`。

## 冷启动断网对照

断网实验使用新的空库 `.run/cold-start-live-api/offline-empty.sqlite3`。独立服务的 HTTP(S) 请求通过指向本机关闭端口的代理；实际 `urllib` 外部请求失败。trace 显示巨潮证券搜索 URL `https://www.cninfo.com.cn/new/information/topSearch/query`，参数为 `keyWord=601318&maxNum=10`，结果为 `URLError`，没有 HTTP 成功响应。浏览器随后查询本地关键词，API 返回 0 条；页面没有资讯卡片或“加载更多”；数据库最终 `document_count=0`，完整性为 `ok`。

这证明空库离线时页面不会回退到试玩数据库、历史缓存或 Mock 资讯。证券识别在断网时失败属于外部搜索不可达，并非已确认该证券不存在。浏览器截图：[断网空库结果](.run/cold-start-live-api/offline-empty-database.png)；原始请求日志：[offline-proxy-verification.jsonl](.run/cold-start-live-api/offline-proxy-verification.jsonl)。

## 在线冷启动结果

在线调用的巨潮接口：

- 证券候选：`POST https://www.cninfo.com.cn/new/information/topSearch/query`，参数 `keyWord=<代码>&maxNum=10`。
- 公告列表：`POST https://www.cninfo.com.cn/new/hisAnnouncement/query`，参数包含 `stock=<代码>,<orgId>`、`tabName=fulltext`、`pageSize=10`、`pageNum=1`、`column=sse|szse`、`category=`、`seDate=<近180天开始>~<今天>`、`sortName=time`、`sortType=desc`。
- 样本中所有证券搜索和公告列表请求均返回 HTTP 200。`totalAnnouncement` 是巨潮当前近 180 天公告总数；`announcements` 是本页实际返回条数。

逐只结果。正文质量列顺序是 `extracted / low_quality / empty_text`；“展示”是浏览器真实资讯卡片数。

| 板块 | 代码 / 公司 | security_id | 巨潮近180天总数 | 本页 | 新增 | 失败/不可用正文 | 正文质量 | 页面展示 |
|---|---|---|---:|---:|---:|---:|---:|---:|
| 沪市主板 | 600015 华夏银行 | `CN_A:SSE:600015` | 37 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 沪市主板 | 600028 中国石化 | `CN_A:SSE:600028` | 109 | 10 | 10 | 9 | 1 / 9 / 0 | 10 |
| 创业板 | 300122 智飞生物 | `CN_A:SZSE:300122` | 37 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 深市主板 | 003035 南网能源 | `CN_A:SZSE:003035` | 36 | 10 | 10 | 1 | 9 / 0 / 1 | 10 |
| 创业板 | 301155 海力风电 | `CN_A:SZSE:301155` | 7 | 7 | 7 | 0 | 7 / 0 / 0 | 7 |
| 科创板 | 688418 震有科技 | `CN_A:SSE:688418` | 65 | 10 | 10 | 1 | 9 / 1 / 0 | 10 |
| 科创板 | 688396 华润微 | `CN_A:SSE:688396` | 21 | 10 | 10 | 4 | 6 / 0 / 4 | 10 |
| 科创板 | 688200 华峰测控 | `CN_A:SSE:688200` | 112 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 深市主板 | 000895 双汇发展 | `CN_A:SZSE:000895` | 27 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 创业板 | 301095 广立微 | `CN_A:SZSE:301095` | 51 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 深市主板 | 000783 长江证券 | `CN_A:SZSE:000783` | 69 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 科创板 | 688099 晶晨股份 | `CN_A:SSE:688099` | 13 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 沪市主板 | 600066 宇通客车 | `CN_A:SSE:600066` | 28 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 科创板 | 688332 中科蓝讯 | `CN_A:SSE:688332` | 37 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 深市主板 | 002049 紫光国微 | `CN_A:SZSE:002049` | 128 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 创业板 | 300413 芒果超媒 | `CN_A:SZSE:300413` | 34 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 沪市主板 | 600019 宝钢股份 | `CN_A:SSE:600019` | 33 | 10 | 10 | 1 | 9 / 1 / 0 | 10 |
| 创业板 | 300595 欧普康视 | `CN_A:SZSE:300595` | 38 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 深市主板 | 002001 新和成 | `CN_A:SZSE:002001` | 44 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |
| 沪市主板 | 600061 国投资本 | `CN_A:SSE:600061` | 55 | 10 | 10 | 0 | 10 / 0 / 0 | 10 |

## 分项成功率

- 证券识别：20/20（100%）。每只都从实时巨潮候选响应中找到精确代码，市场/交易所身份符合板块预期。
- 公告采集：20/20（100%）公告列表 API HTTP 200 且返回公告。本页合计 197 条；301155 的巨潮近 180 天总数为 7，因此返回 7 条。
- 首轮入库：`new` 合计 197。PDF 处理状态合计为 181 `extracted`、11 `low_quality`、5 `empty_text`；`failed` 共 16，均对应正文质量不足或空正文，不是公告列表 HTTP 失败。
- 正文提取：181/197 = 91.9% 得到可用清洗正文；低质量 11/197 = 5.6%；空文本 5/197 = 2.5%。低质量和空文本记录仍保留标题、发布时间、证券身份及 PDF 链接，没有生成替代正文。
- 前端展示：20/20 只证券均成功渲染各自真实响应的公告卡片，首轮合计 197 条。正文不可用项显示质量状态和原文链接。

上述分母不同：证券识别按证券数计；公告采集按证券列表响应计；正文质量按公告/PDF 条目计；前端可用性同时按证券数和条目数记录。不能把“识别成功”当作“正文提取成功”。

## API 原始证据与截图

每只证券的实际 `topSearch` / `hisAnnouncement` URL、完整参数、HTTP 状态、证券响应字段以及公告编号/标题/证券代码/PDF 路径，见 [online-external-requests.jsonl](.run/cold-start-live-api/online-external-requests.jsonl)。逐只 API 响应汇总见 [report.json](.run/cold-start-live-api/report.json)。

每 5 只保存一张实际浏览器截图：

- [海力风电 301155](.run/cold-start-live-api/online-301155.png)（近 180 天仅 7 条，展示全部 7 条）；
- [广立微 301095](.run/cold-start-live-api/online-301095.png)；
- [紫光国微 002049](.run/cold-start-live-api/online-002049.png)；
- [国投资本 600061](.run/cold-start-live-api/online-600061.png)。

## 重复抓取、缓存与上游变化

同一隔离在线库再次通过浏览器选择华夏银行 `600015` 和中国石化 `600028`。自动选择先使用近期检查结果；手动点击“更新该证券公告”会绕过自动检查间隔并重新请求巨潮。复抓 HTTP 200，均 `new=0`、`duplicate=10`；中国石化的 9 条低质量 PDF 仍以低质量计入 failed，不会重复新增。证据见 [idempotence-results.json](.run/cold-start-live-api/idempotence-results.json) 及 [idempotence-external-requests.jsonl](.run/cold-start-live-api/idempotence-external-requests.jsonl)。

复查期间观察到一项独立的上游变化：华夏银行相同公告页请求（相同 180 天范围、page 1、pageSize 10）在约 6 分钟间隔后仍返回总数 37，但本页第 10 条从 `1225647515`《华夏银行2026年第三季度报告》变为 `1225647572`《华夏银行关于召开2026年第一次临时股东会的通知》。后者约在 04:19:30 入库，使数据库从首轮 197 条增至最终 198 条。这是巨潮同一页响应内容发生变化，不是本地历史数据或缓存污染。条目入库后再次对当前页面抓取，确认 `new=0, duplicate=10`。

最终在线数据库为 198 条：182 `extracted`、11 `low_quality`、5 `empty_text`，SQLite `integrity_check=ok`。多出的 1 条是上述复查期间新出现在源端响应中的公告。

## 问题定位与边界

20 只样本没有证券识别失败或公告 API HTTP 失败。正文不可用来自巨潮公告 PDF 的 `low_quality` 或 `empty_text` 解析状态，不能误读为“没有公告”。巨潮近 180 天记录数通常大于首屏 10 条；本实验没有翻页，页面需要用户继续点击“加载更多”才会调用后续页。

这是分层随机小样本，不是证券目录普查，也不证明全部 A 股都可搜索、公告历史完整或所有 PDF 均可提取。接口范围受巨潮响应、180 天时间窗、当前分页及 PDF 内容质量限制。

## 可复现实验脚本

主脚本：[cold_start_live_api_experiment.py](research/cold_start_live_api_experiment.py)；对既有隔离库进行浏览器幂等性复验：[cold_start_idempotence_check.py](research/cold_start_idempotence_check.py)。脚本创建独立数据库及端口，不打开、删除或修改原试玩数据库。本轮没有修改业务代码、前端、服务器配置，也没有部署。
