# 隔离证据索引

本目录只含模拟界面、文本日志与脚本快照。主报告给出截图与复现步骤。文件名数字为 CSS 视口宽度。所有时间均为本机观察值。

## 环境与复测

1. 在全新的临时目录复制当前版本跟踪源码（包括暂存的历史实现），勿带真实配置、数据及 Cookie。使用 Python 3.13、Node 24，在副本内准备锁文件依赖。本次复制已安装依赖。执行 python3 -m unittest discover -s tests、npm --prefix frontend run lint 和 npm --prefix frontend run build。结果见 [run.txt](run.txt)。摘录里配置异常来自单独的空板块实验。
2. 以下仅限一次性副本，种子脚本会重建目标文件。运行 python3 scripts/seed_test_db.py。复制 config.example.json 为 valid.json，database.environment 设为 test，site.base_url 设为 https://forum.example.com，list_sync.forums 填 901 至 904 对应“示例技术交流、示例日常分享、示例工具笔记、示例作品展示”。不配置登录，勿触发真实采集。空板块对照仅将 forums 改回空对象。
3. 用 python3 forum_api.py --host 127.0.0.1 --port 19844 --config valid.json。Playwright 使用本地 Chrome、独立上下文、拦截非本机页面请求。将 .cjs.txt 快照复制到副本根目录去掉 .txt，准备可解析的 playwright 模块（本次绝对依赖路径已换成模块名）。mobile 测快速搜索、关面板后连续阅读和历史；new 测双端有评论详情、上限页、点击搜索、503 与刷新恢复；seen 需将临时服务端口换成 19845，使用此前未读的两个 tid。各轮可重建种子，列表排名会随之前的已看变化。初轮桌面连续阅读按报告手动步骤，摘要见 run.txt。
4. [extra](extra.log.txt) 和 [seen](seen.log.txt) 行内数组依次为文档宽度、滚动 Y、当前文档历次长任务毫秒、元素数，跨 SPA 导航会累计，不能相加。run.txt 数组后两项为元素数、paint 时间。首次 503 观察窗口短于两次请求加重试等待，最终证据使用延长等待的完整重跑。
5. 将 .py.txt 复制到一次性副本根目录去掉 .txt，按 bench、overlap、upgrade、faults 运行。bench **覆盖 synthetic.db 和 restore.db**，仅在没有同名资产的临时目录执行。它建立合成库、榜单和关闭连接后的恢复副本。overlap 在恢复副本重建排名并测读写，upgrade 用临时库模拟 v4 及读取合成库洞察，faults 使用测试管理夹具，模拟列表抓取函数返回登录 HTML 的真实解析结果。随机顺序和耗时每次不同。
6. 原始输出对应 [规模](bench.log.txt)、[交错](concurrent.log.txt)、[升级](upgrade.log.txt)、[异常与历史](faults.log.txt)。不包含实际网络吞吐、登录服务或原站页面测试。测试后停止临时服务。
