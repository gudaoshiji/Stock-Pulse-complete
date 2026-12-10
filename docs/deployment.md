# 本次课程分支的部署预案与回滚（未执行）

> 本文保留2026-12-07审查时的历史状态。2026-12-10的最终代码与本地验收见[最终验收](../FINAL_COURSE_ACCEPTANCE.md)，用户自行执行的增量部署命令见[手动部署](manual-deployment.md)。本次由用户自行部署，不代表文中预案已在服务器执行。

本轮只在本地审查。没有连接学校服务器、验证在线地址、修改端口/代理、复制正文数据或部署。既有 [V1 Mock站点](http://bupt.ibyteai.com:22988/) 保持不动；地址由项目所有者提供，不能据此推断SSH端口、可用新端口或目录权限。

## 发布边界与阻碍

推荐归档候选 **v1.1.0-rc.1**，不创建标签、不合并main。本分支CP1–CP3在本地通过；当前不建议公开运行真实正文接口：

1. 真实公告/社交正文的公开转载、长期缓存和展示授权尚未确认。JuFlow MIT许可仅覆盖代码。
2. `GET /api/intel`可返回完整raw/clean正文，`POST /api/intel/fetch`可触发采集；API没有身份认证。CORS不能代替访问控制，不能因为浏览器跨域受限就对公网放心开放。
3. 学校服务器PyPI访问问题已有用户反馈，但本轮没有重新连接确认；离线依赖包与行情/公告HTTPS连通是两个独立条件。
4. 新分支不能覆盖V1的运行目录、虚拟环境、端口、PID文件、日志和数据。默认SQLite路径随代码目录变化，不适合作为版本切换后的持久存储位置。

当前可选方式：本机个人研究；或今后经用户授权在独立私有端口启动，用个人SSH隧道访问。**本轮不执行任何服务器命令**。若将来需要老师公开访问，先解决内容展示权限、入口鉴权与写入采集保护，不能只修改`HOST=0.0.0.0`。

## 未来在服务器上需核验的条件

| 类别 | 需核验 | 本轮状态 |
|---|---|---|
| 系统/安装 | Python版本、CPU架构、glibc、虚拟环境/SQLite可用、目标Python的wheel兼容标签 | 本地Windows全新环境通过；本地WSL结果见审查报告，不能代表学校服务器 |
| 目录/用户 | 获准工作目录、运行用户、可写数据/日志/备份目录、空间配额 | 未验证 |
| 网络入口 | 独立私有HTTP端口、是否有统一代理/子路径、SSH隧道政策 | 未验证；当前前端绝对`/src/`和`/api/`路径，默认只支持站点根路径 |
| 网络出口 | DNS/TLS到巨潮及附件主机；是否允许代理、代理生命周期、证书链 | 本地成功；学校未验证 |
| 权限 | 数据展示许可、访问者范围、采集频率、备份和删除期限 | 公开许可未确认 |
| 常驻服务 | 学校是否允许nohup/systemd用户服务、退出SSH后进程策略 | 未验证 |

## 最小网络依赖

| 源 | 域名及用途 | 依赖 |
|---|---|---|
| 巨潮 | `www.cninfo.com.cn`证券POST及公告列表POST；`static.cninfo.com.cn` PDF GET | HTTPS/DNS，通常无需Key/Cookie，公开接口可能变更或限流 |
| JuFlow公开页 | `youzhiyouxing.cn`、`www.tgb.cn`的robots及限定文章路径 | HTTP 200及有效策略/选择器；不跟随跳转，不通过RSSHub绕限 |
| Python依赖 | 兼容的wheelhouse或获准PyPI源 | 包版本、Python ABI、OS/CPU/glibc必须匹配 |
| 前端 | ES模块/CSS/SVG同源静态资源 | 无npm安装/构建和远程字体依赖；Swagger页面自身可能使用CDN，不影响应用页面及原始OpenAPI |

源端403/429/超时须保留失败状态、停止/降频，不绕验证码或伪造成功。不得因为曾经通过代理访问其他行情提供商，就推断巨潮和社交站在学校也可用。

`HTTP_PROXY`/`HTTPS_PROXY`由环境提供，`NO_PROXY`至少包括`127.0.0.1,localhost`，以免应用本机HTTP验收走外部代理。若将来采用SSH反向隧道，服务器回环代理只有隧道建立且对端服务运行时才可用；不在代码硬编码某个地址/密钥，也不把隧道存在当成持久在线服务。下次部署前需以目标运行用户分别验证证券POST、列表POST和一份附件GET。

## 无法访问PyPI时的离线依赖方案

在**与服务器OS、CPU、Python版本兼容的联网Linux环境**准备；不要把本次Windows 32位虚拟环境或wheel直接上传给Linux，也不要拿Windows Python3.13的完整freeze假定适合Linux Python3.10。

```bash
python3 -m venv build-venv
build-venv/bin/python -m pip download --only-binary=:all: --dest wheelhouse -r backend/requirements.txt
```

然后在目标环境的全新虚拟环境中，从获准传输的wheelhouse执行：

```bash
.venv/bin/python -m pip install --no-index --find-links /APPROVED/PATH/wheelhouse -r backend/requirements.txt
.venv/bin/python -m pip check
```

`/APPROVED/PATH`须由用户核实。上面是未来步骤，本轮没有上传或在学校执行。若缺wheel，不应临时在受限服务器上无限尝试编译；回到兼容构建环境补全。`pypdf`、部分开发依赖及传递依赖采用范围版本，解析结果可能随时间变化；归档时记录**目标平台**实际解析版本与wheel哈希，离线安装后再测试。本轮记录的环境freeze仅作该平台证据，不是跨平台锁文件。

## 数据路径、配置与启动预案

将来获准后，使用独立发行目录和环境，例如个人获准根目录下：

```text
stock-pulse-v1/                 既有V1，不操作
intel-releases/v1.1.0-rc.1/     候选代码及该版本独立.venv
intel-state/stock_intel.sqlite3 私有持久数据（代码目录之外）
intel-state/backups/            私有一致性备份
intel-releases/.../.run/        此版本PID/日志；限制权限和日志保留
```

变量通过终端或经审查的服务配置加载（`.env`不会自动读取）：

| 变量 | 建议 |
|---|---|
| `A_SHARE_INTEL_DB` | 服务器已核实的**绝对私有路径**，父目录归运行用户、目录700、文件600；禁止由Web静态目录提供 |
| `HOST` / `PORT` | `127.0.0.1`和另行获准私有端口；用`bash scripts/start.sh`读取；直接uvicorn命令须显式传`--host/--port` |
| `PYTHON` | 该候选发行目录内`.venv/bin/python`的绝对路径；管理脚本支持此变量 |
| `CORS_ORIGINS` | 仅确需分离前端时配置准确来源；同源8000入口不依赖额外CORS放行 |
| `HTTP_PROXY/HTTPS_PROXY/NO_PROXY` | 仅在目标环境验证需要且获准时设置，不提交凭据 |

`A_SHARE_INTEL_DB`未设置会在`backend/data/`建表；只提供静态首页也会导入路由并初始化库，因此目录必须可写。不要将真实库置于`frontend/`。市场身份v2迁移会在旧SQLite同目录创建`<数据库名>.pre-market-migration.bak`后再事务化迁移文档、来源主键、观测和标签；旧`announcements`表保留并导入，原始/清洗文本逐条不覆盖。部署前仍应在工作副本验证自动备份和新版本，另做受控一致性备份；降级前停写，不能将新结构给旧版写入。

本次优先一个Uvicorn worker；采集锁/限频在进程内，不能视为多worker/多机器全局配额。20秒单次源请求、最长240秒前端采集等待都需要入口代理相容配置，但本轮未做压测。普通课程本地演示不需要引入队列、Redis或集群。

### 启动脚本限制

- `scripts/start.sh`、`manage.sh`是Linux Bash脚本，Git追踪模式100644，使用`bash scripts/...`而非直接`./scripts/...`。
- Git中的脚本原件为LF。本机Windows的`core.autocrlf=true`会影响`git archive`导出换行，实测CRLF归档在Linux报`pipefail`无效；用`git -c core.autocrlf=false archive --format=tar --output=release.tar 4633153`导出的LF快照，原启动脚本实测通过。未来应替换为实际获准发行提交，并先检查归档内换行，不能将压缩包等同Linux可运行包。
- 本地WSL Python3.10的空库启动约13.8秒，原`smoke.py`约6秒就绪窗口实测失败；60秒独立HTTP检查通过。部署时用有界但充足的健康等待，不以管理脚本2秒存活或smoke一次失败代替实际健康检查。本轮未改这些代码。
- `manage.sh`在当前发行目录下管理`.run/pulse.pid`和日志；V1/候选必须各在不同目录、不同端口启动，不能共用管理路径。
- 脚本不是正式服务管理器；Windows本轮用uvicorn直接启动/停止，本机Linux验证结果见报告。学校进程常驻政策须另测。
- `scripts/dev_frontend.py`仅GET，POST501，不能用它作为本次采集入口。完整功能从FastAPI同源入口访问。

## 将来的最小部署验证流程（本轮均未执行）

1. 先明确私有演示还是公开服务；未获授权的正文只保留个人访问范围。保持V1运行不动。
2. 核验目标OS/Python/端口/用户/路径，准备兼容离线依赖和独立代码/环境，验证`pip check`。
3. 设置独立私有数据路径，空库初始化；检查Mock健康与场外空查询。
4. 只对一只证券少量真实采样，检查列表/PDF链路、raw/clean、时间、重复0新增和前端；不上传本地研究数据替代运行结果。
5. 若获准使用反向代理，限制访问者并对完整`/api/intel`前缀实施同样访问控制，不能只藏页面或只封POST；无授权时不得公开GET正文。
6. 记录提交ID、环境、依赖、数据路径、备份、实际结果，再由用户决定是否切换入口。一次一项，不覆盖V1。

## 回滚方案

- **版本回滚**：旧代码/虚拟环境保持不动。停止的是候选目录内的进程（核对PID、cwd与端口），关闭候选入口；继续原V1入口即可，不需要`git reset --hard`，也不改main或`v1.0.0`。
- **数据回滚**：代码和数据库分开处理。需要还原时先停候选写入，用SQLite备份API产生一致性快照或完全关闭连接后复制；WAL模式时不能只复制主文件遗漏`-wal`。恢复到新私有路径并更改`A_SHARE_INTEL_DB`，不要覆盖唯一原库。
- **升级备份**：记录候选首次启动前的库哈希/备份和旧版本ID；初次上线为空库也记录，不把已有未授权研究样本作为部署备份。
- **依赖/网络回滚**：保留上一环境和wheelhouse；撤销候选的代理/服务配置，不能误停服务其他项目的代理。真实库可能已有新增信息，回滚代码不等于删除这些信息，应先另存保留。

当前建议发布的是候选代码及说明，部署前仍需逐项核验。公开场外数据服务处于**不可发布**状态，不影响V1 Mock已有演示。
