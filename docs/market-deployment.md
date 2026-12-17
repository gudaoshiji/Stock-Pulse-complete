# 第三次作业学校服务器部署与回滚

本轮只在本机和本机 Ubuntu 22.04 验证。以下步骤供本地验收后使用，未执行远程操作。保留原站、旧目录和原虚拟环境。原站外部端口不能用于推断内部端口或实际路径。

## 准备源码

在 Windows 项目根目录用 PowerShell 生成仅含已提交代码的归档。不要连同 .run、.env、虚拟环境或数据库上传。

```powershell
git status -sb
git log -1 --oneline
git -c core.autocrlf=false archive --format=tar --output=stock-pulse-third.tar HEAD
Get-FileHash stock-pulse-third.tar -Algorithm SHA256
```

之后经授权把归档放在服务器个人主目录。比对 sha256sum。先确认服务器有 Python 3.10+、venv、pip、可写本地磁盘、允许出站 HTTPS 和可用旁路端口。下面使用全新目录，避免旧库的抓取记录干扰冷启动测试。

```bash
set -euo pipefail
sha256sum "$HOME/stock-pulse-third.tar"
NEW=$(mktemp -d "$HOME/pulse-third-XXXXXXXX")
echo "$NEW"
tar -xf "$HOME/stock-pulse-third.tar" -C "$NEW"
cd "$NEW"
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
.venv/bin/python -m pip check
export HOST=127.0.0.1 PORT=18329
export MARKET_MODE=real
export MARKET_DB="$NEW/.run/data/market.sqlite3"
export A_SHARE_INTEL_DB="$NEW/.run/data/intel.sqlite3"
bash scripts/manage.sh start
bash scripts/manage.sh status
curl -fsS "http://$HOST:$PORT/api/v1/health"
```

预检必须确认 `market_mode=real` 和 `data_source=real`。正式页面没有Mock入口。若需要运行旧行情回归，只能在独立测试进程中设置 `MARKET_MODE=test`，测试入口为 `/demo?demo=1`，不得把该环境暴露给正式用户。

无须 Node、浏览器插件、API Key、AkShare 或 pandas。服务脚本默认单进程。端口若已占用，先换用空闲旁路端口。管理脚本依赖 Linux /proc。变量由启动进程继承，.env.example 不自动加载。

## 旁路验收

在同一 Bash 会话运行。行情需访问 proxy.finance.qq.com，证券和 PDF 需访问巨潮网站及 static.cninfo.com.cn。先确认测试数据的使用权限。不要把代理凭证或数据库放进前端目录。

```bash
.venv/bin/python - <<'PY'
import os, httpx
with httpx.Client(base_url="http://127.0.0.1:"+os.environ["PORT"],timeout=240,trust_env=False) as c:
    for code in ("600519","000858"):
        d=c.get(f"/api/v1/market/{code}/daily?refresh=true").raise_for_status().json()
        assert d["status"]=="network" and len(d["bars"])>250 and d["bars"][-1]["macd"] is not None
        print(d["security_id"],d["last_day"],len(d["bars"]))
    print(c.get("/api/v1/market/600519/benchmark").raise_for_status().json()["returns"]["20"])
    series=c.get("/api/v1/market/600519/comparison?sessions=3").raise_for_status().json()
    assert series["points"][0]["stock_pct"]==series["points"][0]["index_pct"]==0
    event=c.get("/api/v1/market/600519/events/2026-12-14").raise_for_status().json()
    print(event["event_date"],event["windows"])
    assert event["bar"]["close"]==1539.8 and event["windows"][1]["target_date"]=="2026-12-17"
    f=c.post("/api/intel/fetch",json={"query":"600519","market":"CN_A","limit":10}).raise_for_status().json()
    print(f["security_id"],f["total"],f["failed"])
    assert f["security_id"]=="CN_A:SSE:600519" and f["total"]>f["failed"]
PY
```

在已获允许的受限访问环境通过端口转发检查首页、选股、图表、公告锚点和正文对照。查看 .run/pulse.log 确认无异常。旁路失败直接在新目录执行 `bash scripts/manage.sh stop`，旧服务保持不变。

## 切换前提

本版本 API 无鉴权，提供正文、行情、CSV 和手动更新。未核实网站展示、存储和下载权限时保留原站，仅做已获许可范围内的本地实验。学校受限环境也要核实访问者范围、设置访问控制与限流，保证前端和 /api 同源转发，长公告请求需留足超时。见[数据使用说明](market-dashboard.md)。

取得许可且旁路验收成功后，记录原服务目录、环境、监听地址、启动命令及路由。先用 SQLite backup 备份原库，不能只复制运行中的 .sqlite3 主文件。确需沿用原公告时，将备份恢复到新目录独立路径，重设 A_SHARE_INTEL_DB 并复验。保留旧库和进程配置。优先由管理员切换反向代理至新端口并保留旧端口以便回滚。若只能使用固定端口，按[原部署文档](manual-deployment.md)核实进程和映射后先停旁路，再在原目录停旧服务，切回新目录，以核实的 HOST 和 PORT 启动。不要执行旧文档中的 v1.1.0 下载步骤。

切换后重新测试真实网址、移动端、来源标识和公告。出现异常时恢复原代理目标，或在新目录停止新版，在原目录用原环境和原命令启动旧版。复核旧网址可用后结束。此文档不代表学校环境已验证或新版已上线。
