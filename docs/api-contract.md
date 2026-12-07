# REST API 契约

| 方法及路径 | 参数 | 返回 |
|---|---|---|
| GET /api/v1/health | 无 | status, data_source, timestamp |
| GET /api/v1/stocks/search | q（可空，最多64字符） | items: Stock[] |
| GET /api/v1/stocks/{symbol}/quote | 股票代码 | Quote |
| GET /api/v1/stocks/{symbol}/history | range=1D/5D/1M/1Y | symbol, range, points, is_mock |

Stock: symbol, name, market, exchange, currency, is_index。
Quote: Stock + price, change, change_pct, open, prev_close, high, low, volume, turnover, pe, market_cap, as_of, is_mock。价格以对应币种或指数点表示；change_pct 单位百分比；PE、市值允许 null。as_of 是模拟样本当地时间，不是当前更新时间。
History.points: time, open, high, low, close, volume。1D 为最后一日5分钟数据；5D 为最后5个模拟工作日5分钟数据；1M 为22个工作日日线；1Y 为252个工作日日线。均为近似样本周期，不是精确自然月或真实交易日历。

错误：400 非法代码格式，404 未支持代码，422 参数校验失败。FastAPI 的 detail 字段为错误提示或参数错误列表。搜索无匹配返回 200 + 空数组。

## 课程场外信息 API（独立于 Mock 行情）

`POST /api/intel/fetch` 的默认来源是巨潮：

```json
{"query":"SH600519","source":"cninfo","limit":10,"refresh":false}
```

支持六位代码、`SH600519`、`600519.SH`、公司简称；本地规范化代码后由巨潮实时解析证券，不受 Mock 行情目录限制。名称多匹配时 422，请输入完整简称或代码。目前仅验证沪深A股。`limit` 1..10，单次只查一页，不自动翻页。

JuFlow 复用的公开文章采集（每次一篇）：

```json
{"source":"juflow","url":"https://youzhiyouxing.cn/n/materials/2153"}
```

仅允许 HTTPS `youzhiyouxing.cn/n/materials/<id>`、`www.tgb.cn/a/<id>` 的无查询参数/片段链接；先获取 robots，再请求文章，拒绝未确认策略、跳转/登录/挑战页、无正文或未命中唯一文章。不遍历订阅、评论、图片，不使用 Cookie/RSSHub。此分支只限本地课程使用，公开展示、长期采集和转载权限未确认。

采集响应：`total`、`new`、`duplicate`、`failed`、`items[]`；兼容指导书字段 `fetched=total`、`inserted=new`、`skipped=duplicate`。巨潮还返回 `stock_code`、`company_name`。`failed` 是正文获取/解析未成功数，可能与新增元数据记录重叠，不能将四个数相加。采集起点网络失败返回502，不把它当成功零条；证券无匹配404，输入/多匹配422，同进程已有抓取409。

正文成功状态 `extracted`，无文字 `empty_text`、异常字形/控制字符 `low_quality`、下载/解析错误 `download_error:*`/`parse_error:*`；失败记录保留原始结果和明确状态，`clean_content` 为空，不造正文。

`GET /api/intel` 参数：

| 参数 | 取值/含义 |
|---|---|
| `query` | 代码（含前后缀）、公司名、标题或清洗正文关键词；最多64字符，字面匹配 |
| `source` | 空/`all`、`cninfo`、`juflow`，或实际来源名“巨潮资讯网”“有知有行”“淘股吧” |
| `limit` / `offset` | 1..100 / 0..100000 |
| `sort` | `time`最新优先（默认）或`time_asc`；未知日期放后 |
| `scope` / `target` | 基础多标签`market`/`industry`/`stock`；`target`须与`scope`同用；证券target也规范前后缀 |

返回 `total,limit,offset,items[]`。每项包含：`id`、`source_item_id`、`stock_code`、`company_name`、`source`、`title`、`raw_content`、`clean_content`、`url`、`published_at`、`published_raw`、`time_precision`、`time_zone`、`fetched_at`、`parse_status`、`content_kind`、`content_hash`、`labels[]`、`cleaning_actions[]`、`provenance[]`。兼容旧字段 `announcement_id`、`raw_text`、`clean_text`、`source_url`。

时间是ISO8601或仅日期字符串。未知时间为null，精度`unknown`；只给日期时为`day`，不补午夜；巨潮保留原始epoch字符串，规范结果为UTC，精度`millisecond`。无时区的中国站点年月日时分按Asia/Shanghai假设并在`time_zone`明确记录。不会采用JuFlow抓取时刻作为源发布时间。

标签含`scope,target,status,basis,evidence`。来源代码为`source_declared`，词典为`candidate_association`，原站公司名链接为`needs_entity_verification`；均不是市场影响或真假确认。不把“A股股份”自动标为大盘，不把社交@用户名当证券。社交来源没有证实代码时`stock_code`为空，只留名称候选；不把用户输入强行赋给文章。

存储默认 `backend/data/a_share_intel.sqlite3`，可用`A_SHARE_INTEL_DB`修改。`intel_documents.content_hash UNIQUE`以规范证券代码+标题+正文生成SHA-256；`intel_source_items`以来源+编号唯一指向当前版本；`intel_observations`保存原始来源/文字/链接和版本出处。同编号新增事实会保留新内容及旧版本，不做语义合并。

巨潮默认用稳定元数据指纹（标题、时间、附件路径/大小等）复用已成功提取正文；第二次仍真实请求证券映射与公告列表。`refresh=true`可强制重新下载核对附件；若源端悄悄替换正文而元数据完全不变，默认缓存不能发现，需强制核对。重复内容不会计为新增，正文变化会保留版本。

网络保护：巨潮请求间隔至少1秒，超时20秒，JSON限4MiB、PDF限20MiB/300页；JuFlow单页限2MiB，串行请求间隔2秒，无自动重试。代理由标准环境变量`HTTP_PROXY`/`HTTPS_PROXY`提供，不硬编码服务器或密钥。精确重复保存所有来源；尚未做复杂语义去重或自动事实核实。

前端已用纯文本节点展示`clean_content`及`raw_content`；`raw_content`可能是外部HTML，不应直接innerHTML插入。

## 发布前复现与访问边界（4633153审查）

本接口没有身份认证，CORS仅约束浏览器跨域，不能防止其他客户端读取正文或发起采集。当前仅建议本机回环入口，未经授权不可公开真实库/API。前端已用纯文本节点实现raw/clean对照；安全渲染不等于获得内容转载许可。

完整页面及API统一访问`http://127.0.0.1:8000/`。现有5173开发代理只有GET，POST`/api/intel/fetch`实测501；不要从该代理进行本轮CP1–CP3复现。只为测试代理而向后端发起的无效空query，8000直连实测422，未触发外部采集。

从全新空库复现不需要私有样本：按README启动后，GET`/api/intel`应为total0，再通过页面/POST获取600519的10条、立即再获取并比较total/new/duplicate/failed及ID集合，最后GET按代码/公司名/关键词检查双文本。来源网络失败时按实际状态记录，不能要求返回预设10条或伪造0失败。若源端列表更新，新增数允许非0，但须记录新旧公告编号。

时间筛选注意：前端显示北京时间，day精度只显示日期；查询排序使用SQLite时间值排序，但跨源day字段没有精确时刻。精确正文哈希不做语义合并；`refresh=true`可以检查正文在元数据未变化时的替换，默认缓存不能保证发现这类静默修订。

部分验收/研究脚本依赖不随代码发布的私有存档，不能把缺存档失败等同API不可运行。公开clone的核心单元测试、smoke、原行情浏览器脚本及手动实时CP流程不要求这些旧存档，详见README和`RELEASE_READINESS_REVIEW.md`。
