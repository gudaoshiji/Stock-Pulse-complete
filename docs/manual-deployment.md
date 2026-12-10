# V1.1.0 手动增量部署与回滚

本次由项目所有者手动操作；Codex 不执行以下命令、不停止原服务。网页入口仍为 `http://bupt.ibyteai.com:22988/`，SSH 为 `ssh -p 20002 s2024212988@bupt.ibyteai.com`。22988 是用户提供的网页入口，不能据此推断服务器内部监听端口。

## 已确认与未知项

第一次部署的 Git 历史、README 和部署文档提供了项目结构 `stock-pulse/`、虚拟环境 `.venv/bin/python`、入口 `backend.app.main:app` 和 `bash scripts/manage.sh start|stop`。**没有保存已核实的服务器项目绝对目录、当时环境变量或进程管理实际记录**。因此不能编造 `/home/.../Stock-Pulse-complete/...`，也不能假定公网22988就是内部端口。

下面命令在原项目目录读取 `.run/pulse.pid`，核实进程所属账户、工作目录及 Uvicorn 命令，并从命令行读取原 host/port。若历史部署没有使用该 PID 文件或不是该启动方式，预检会停止；请先核实原启动命令，不能用 `pkill python` 或终止其他账户的服务。

**数据许可边界：**目前没有确认巨潮正文在公开网站转载和长期缓存的许可；接口可访问、课程用途以及 JuFlow MIT 代码许可证都不能证明该许可。以下技术预检通过不等于授权通过。公开原始/清洗正文前，应确认课程网站的访问范围及来源许可；未确认时仅做个人或受限课程演示。不要上传本地研究数据库/真实正文样本，新的服务器库从空库按需获取。

## 1. SSH 登录后定位原目录（只读）

```bash
ssh -p 20002 s2024212988@bupt.ibyteai.com
find "$HOME" -maxdepth 6 -type f -path '*/backend/app/main.py' -not -path '*/.venv/*' -print 2>/dev/null
```

从结果确认原站点的 `stock-pulse` 根目录。在**同一个 Bash 会话**执行后续各块。第一行提示输入实际原目录；不需要填入任何密码或API Key。

```bash
set -euo pipefail
read -r -p '原 stock-pulse 根目录的绝对路径: ' PULSE_ORIGINAL_DIR
cd -- "$PULSE_ORIGINAL_DIR"
export PULSE_OLD_ROOT="$PWD"
test -f backend/app/main.py
test -x .venv/bin/python
test -r .run/pulse.pid
export PULSE_OLD_PID="$(cat .run/pulse.pid)"
export PULSE_OLD_PY="$PULSE_OLD_ROOT/.venv/bin/python"

# 只读取当前账户的原进程；导出其真实监听参数，不读取/打印整个环境。
eval "$("$PULSE_OLD_PY" - <<'PY'
import os, pathlib, shlex
pid=os.environ['PULSE_OLD_PID']
if not pid.isdigit(): raise SystemExit('PID文件无效；请核实原服务')
proc=pathlib.Path('/proc')/pid
if proc.stat().st_uid != os.getuid(): raise SystemExit('PID不属于当前账户')
if (proc/'cwd').resolve() != pathlib.Path(os.environ['PULSE_OLD_ROOT']).resolve():
    raise SystemExit('PID工作目录与原项目不符')
args=(proc/'cmdline').read_bytes().decode().split('\0')
if 'uvicorn' not in args or 'backend.app.main:app' not in args:
    raise SystemExit('不是历史文档的Uvicorn启动方式；先核实实际管理方式')
if '--host' not in args or '--port' not in args:
    raise SystemExit('未查明原host/port；请勿猜测公网22988对应关系')
for name, flag in [('PULSE_BIND_HOST','--host'),('PULSE_BIND_PORT','--port')]:
    value=args[args.index(flag)+1]
    print('export '+name+'='+shlex.quote(value))
print('export PULSE_PROCESS_VERIFIED=1')
PY
)"
test "${PULSE_PROCESS_VERIFIED:-0}" = 1
printf '原服务目录=%s，PID=%s，内部监听=%s:%s\n' "$PULSE_OLD_ROOT" "$PULSE_OLD_PID" "$PULSE_BIND_HOST" "$PULSE_BIND_PORT"
"$PULSE_OLD_PY" --version
```

如果这里停止，原站点未被改动。不要跳过校验；可把确认过的原目录/启动方式用于后续手动调整。

## 2. 旁路安装、备份及巨潮预检（原服务继续运行）

```bash
export PULSE_VERSION=v1.1.0
export PULSE_STAMP="$(date -u +%Y%m%dT%H%M%SZ)"
export PULSE_RELEASE="$(dirname "$PULSE_OLD_ROOT")/stock-pulse-releases/${PULSE_VERSION}-${PULSE_STAMP}"
export PULSE_BACKUP="$(dirname "$PULSE_OLD_ROOT")/stock-pulse-backups/${PULSE_STAMP}"
export PULSE_STATE="$(dirname "$PULSE_OLD_ROOT")/stock-pulse-state/${PULSE_VERSION}"
mkdir -p -- "$PULSE_BACKUP" "$PULSE_STATE" "$(dirname "$PULSE_RELEASE")"
chmod 700 "$PULSE_BACKUP" "$PULSE_STATE"
"$PULSE_OLD_PY" -m pip freeze > "$PULSE_BACKUP/v1-requirements.txt"
tar --exclude='./.venv' --exclude='./.run' --exclude='./backend/data' --exclude='./.git' \
    -czf "$PULSE_BACKUP/v1-source.tar.gz" -C "$PULSE_OLD_ROOT" .
printf '%s\n' "$PULSE_OLD_ROOT" > "$PULSE_BACKUP/old-root.txt"
printf '%s\n' "$PULSE_BIND_HOST" "$PULSE_BIND_PORT" > "$PULSE_BACKUP/old-listener.txt"
# 原 .venv、代码、数据和启动脚本原地保留；不执行git pull覆盖运行目录。
git clone --branch "$PULSE_VERSION" --single-branch \
    https://github.com/gudaoshiji/Stock-Pulse-complete.git "$PULSE_RELEASE"
"$PULSE_OLD_PY" -m venv "$PULSE_RELEASE/.venv"
export PULSE_NEW_PY="$PULSE_RELEASE/.venv/bin/python"
if [ -n "${PULSE_WHEELHOUSE:-}" ]; then
    "$PULSE_NEW_PY" -m pip install --no-index --find-links "$PULSE_WHEELHOUSE" -r "$PULSE_RELEASE/backend/requirements.txt"
else
    "$PULSE_NEW_PY" -m pip install --timeout 20 --retries 0 -r "$PULSE_RELEASE/backend/requirements.txt"
fi
"$PULSE_NEW_PY" -m pip check

# 无外网PyPI时在联网的相同Linux/Python环境准备wheelhouse，上传后设置
# export PULSE_WHEELHOUSE=/实际路径/wheelhouse
# 再执行上面的pip安装块；不要复用Windows虚拟环境或升级旧环境。

# 核实真实证券POST、公告POST以及一份PDF。只读取，不写正式数据库。
cd "$PULSE_RELEASE"
"$PULSE_NEW_PY" - <<'PY'
from backend.app.intel.adapter import CNINFOAdapter
a=CNINFOAdapter()
s=a.resolve_security('600519','CN_A')
rows=a.list_announcements(s,limit=1,page=1,days=180)
assert rows, '巨潮未返回测试公告，停止切换'
pdf=a.download_pdf(rows[0]['adjunctUrl'])
assert pdf.startswith(b'%PDF-'), '附件不是PDF，停止切换'
print('CNINFO预检通过',s.security_id,'公告总数',rows.source_total,'PDF字节数',len(pdf))
PY

# 用版本外的私有持久库，保留已存在的此版本数据库并先一致性备份。
export A_SHARE_INTEL_DB="$PULSE_STATE/stock_intel.sqlite3"
"$PULSE_NEW_PY" - <<'PY'
import os, pathlib, sqlite3
p=pathlib.Path(os.environ['A_SHARE_INTEL_DB'])
if p.exists():
    destination=pathlib.Path(os.environ['PULSE_BACKUP'])/'pre-upgrade.sqlite3'
    with sqlite3.connect(p) as src, sqlite3.connect(destination) as dst: src.backup(dst)
    os.chmod(destination,0o600)
PY
export PULSE_TEST_PORT="$("$PULSE_NEW_PY" - <<'PY'
import socket
with socket.socket() as s:
    s.bind(('127.0.0.1',0)); print(s.getsockname()[1])
PY
)"
PYTHON="$PULSE_NEW_PY" HOST=127.0.0.1 PORT="$PULSE_TEST_PORT" bash scripts/manage.sh start
"$PULSE_NEW_PY" - <<'PY'
import os,time,urllib.request
url='http://127.0.0.1:'+os.environ['PULSE_TEST_PORT']+'/api/v1/health'
for _ in range(120):
    try:
        with urllib.request.urlopen(url,timeout=2) as r:
            assert r.status==200; print('旁路健康检查通过'); break
    except OSError: time.sleep(.5)
else: raise SystemExit('旁路启动失败；原服务未停止，检查新版.run/pulse.log')
PY
chmod 600 "$A_SHARE_INTEL_DB"
bash scripts/manage.sh stop
"$PULSE_NEW_PY" -m pip freeze > "$PULSE_BACKUP/v1.1.0-requirements.txt"
git rev-parse HEAD > "$PULSE_BACKUP/new-commit.txt"
```

以上步骤若安装或源访问失败会停止，不会终止旧服务。代理如确有需要，由你在该会话设置 `HTTP_PROXY`/`HTTPS_PROXY`，并设置 `NO_PROXY=127.0.0.1,localhost`；不要把本机失效SSH隧道当作持久网络条件。不要把其他服务器的代理端口照搬过来。

## 3. 确认展示权限及旁路预检后切换（短暂中断）

以下复用刚才核实的原监听地址和内部端口，不调整学校公网映射。启动新版本失败时自动尝试恢复原目录原环境；不删除任何版本。

```bash
(
set -euo pipefail
rollback_on_error() {
    trap - ERR
    cd "$PULSE_RELEASE"
    bash scripts/manage.sh stop || true
    cd "$PULSE_OLD_ROOT"
    PYTHON="$PULSE_OLD_PY" HOST="$PULSE_BIND_HOST" PORT="$PULSE_BIND_PORT" bash scripts/manage.sh start
    printf '新版切换失败，已尝试恢复V1。请检查原站点及日志。\n' >&2
}
trap rollback_on_error ERR
cd "$PULSE_OLD_ROOT"
bash scripts/manage.sh stop
cd "$PULSE_RELEASE"
PYTHON="$PULSE_NEW_PY" HOST="$PULSE_BIND_HOST" PORT="$PULSE_BIND_PORT" bash scripts/manage.sh start
"$PULSE_NEW_PY" - <<'PY'
import os,time,urllib.request,json
port=os.environ['PULSE_BIND_PORT']
for _ in range(120):
    try:
        with urllib.request.urlopen('http://127.0.0.1:'+port+'/api/v1/health',timeout=2) as r:
            assert r.status==200; print(r.read().decode()); break
    except OSError:time.sleep(.5)
else:raise SystemExit('新服务健康检查失败')
with urllib.request.urlopen('http://127.0.0.1:'+port+'/api/intel?query=600519',timeout=10) as r:
    assert r.status==200;print('新版资讯API可用，当前600519本地记录数',json.load(r)['total'])
PY
trap - ERR
)
printf '新目录: %s\n数据库: %s\n旧目录: %s\n备份: %s\n' "$PULSE_RELEASE" "$A_SHARE_INTEL_DB" "$PULSE_OLD_ROOT" "$PULSE_BACKUP"
```

健康检查的 `data_source=mock` 仅描述原行情模块，不代表场外资讯是 Mock。新库可能为0条，需在浏览器选择600519真实采集才能验证。

## 4. 从原网址验收与手动回滚

访问 [原网站](http://bupt.ibyteai.com:22988/)，强制刷新后输入600519，选择贵州茅台；等待公告列表出现，打开“查看原文与清洗对照”。展开开发验收统计，第一次采集显示新增，点击“更新该证券公告”再检验新增0及重复数。服务器持久库按 `A_SHARE_INTEL_DB` 保存；重启时继续显式传入此变量。普通关键词仅搜索已入库正文，并不是巨潮全网关键词采集。

遇到页面/API不可达，先保留日志，回滚到原站点：

```bash
cd "$PULSE_RELEASE"
bash scripts/manage.sh stop
cd "$PULSE_OLD_ROOT"
PYTHON="$PULSE_OLD_PY" HOST="$PULSE_BIND_HOST" PORT="$PULSE_BIND_PORT" bash scripts/manage.sh start
```

新版数据库不删除、不交给旧代码写入。V1代码、原虚拟环境和`v1.0.0`标签均保留。以上全部为待手动执行命令，本地验收不能代替学校部署后的浏览器验收。
