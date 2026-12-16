第三次作业以[行情看板验收](../MARKET_DASHBOARD_ACCEPTANCE.md)为准。下文保留历史要求。

本次第二次作业的最终四项要求及实际结果见[FINAL_COURSE_ACCEPTANCE.md](../FINAL_COURSE_ACCEPTANCE.md)。以下保留第一次作业历史要求，不代表当前线上部署状态。

# 课程要求对照

以下编号保留第一次课程的历史要求；其中“待验证/待交付”是当时状态。当前分支第二次课程的CP1–CP3实际结果、启动限制及发布结论以[发布前审查](../RELEASE_READINESS_REVIEW.md)和[README](../README.md)为准；不据此推断本分支已经部署。

1. Vibe Coding 可运行的前后端分离项目：frontend 与 backend 分目录，独立开发进程，真实 HTTP JSON API。
2. 股票输入→后端返回→前端展示：app.js / api.js / main.py / data.py / chart.js；Mock 数据明确标记。
3. 正常启动和访问：后端测试与真实 HTTP smoke 测试已通过；浏览器交互测试待本地验证。
4. 自由设计：中文 Apple 风格品牌首页、暗黑金融图区、主题/配色切换、响应式设计与部署脚本。
5. 最终交付代码仓库和在线地址：项目所有者提供的在线地址为 http://bupt.ibyteai.com:22988/；代码发布到 GitHub 待完成。
6. 一页纸报告：用户要求本阶段不生成，留待实际验证和部署后完成。

本项目参考需求 HTML 的功能、暗黑视觉及四个接口，按用户要求改为学校服务器、全中文和 Apple 风格首页。未知标的明确返回错误；不采用附件中为任意未知代码自动编造行情的建议。React 等框架因 npm 获取受限替换为原生前端，教师允许框架不限。课程最终交付稳定版为 Git 标签 `v1.0.0`，真实行情开发留在 `feature/real-data`。
