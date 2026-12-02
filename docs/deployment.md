# 学校 Linux 服务器部署

用户已确认可尝试以 `bupt.ibyteai.com` 替代原 IP 登录。SSH 端口 22988，**不是网页访问端口**。本项目未验证服务器连接、系统环境、网络权限和 Web 入口。

在本地终端：

```bash
ssh -p 22988 YOUR_SCHOOL_USER@bupt.ibyteai.com
```

替换 YOUR_SCHOOL_USER 为自己的账号。首次登录验证服务器指纹；不要在代码、公开仓库或命令中保存密码。登录后检查 `python3 --version`、`pwd`、`cat /etc/os-release`、`ss -lnt`。仅在学校允许的目录、端口和账户权限下部署。

将 ZIP 上传至个人目录，或 clone 自己的 Git 仓库。解压，进入 stock-pulse 根目录，创建独立 Python 环境并安装依赖：

```bash
python3 -m venv .venv
.venv/bin/python -m pip install -r backend/requirements.txt
bash scripts/start.sh
```

默认监听 127.0.0.1:8000，仅服务器本机可访问。可用 SSH 隧道进行个人验证（在本地另开终端）：

```bash
ssh -p 22988 -L 18000:127.0.0.1:8000 YOUR_SCHOOL_USER@bupt.ibyteai.com
```

打开 http://127.0.0.1:18000；这不是老师可直接访问的交付地址。

正式对外访问必须先确定老师提供的 Web 端口、反向代理或其他访问方式。如获准直接绑定 HTTP 端口，执行 `HOST=0.0.0.0 PORT=获准端口 bash scripts/manage.sh start`（把“获准端口”替换为数字）。仅为个人隧道使用时继续绑定 127.0.0.1。`bash scripts/manage.sh status` 查看状态，`stop` 停止，`restart` 重启（需重新传入 HOST/PORT）。日志 `.run/pulse.log`。进程管理脚本是 Linux 普通用户方式，退出 SSH 后能否持续运行取决于服务器策略。若老师提供统一代理路径，可能需要额外配置根路径及静态资源路径，目前默认部署在站点根路径 `/`。

通过实际获准的 Web 入口检查首页、`/api/v1/health`、搜索和图表，并从老师验收环境确认可达。不要将 SSH 端口填入 HTTP 地址，也不要擅自修改系统防火墙或其他用户服务。
