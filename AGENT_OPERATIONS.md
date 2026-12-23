# MindSpeed-Agent 运营

[线上看板](https://zqwenn.github.io/ascend-knowledge-hub/#agents) · [RMSNorm 隔离演示](https://zqwenn.github.io/ascend-knowledge-hub/#agents/demo)

在包含 knowledge/hub.py 的 MindSpeed-Agent 根目录执行。仅当用户同意匿名统计时执行 enable。它下载公开目录并创建随机客户端 ID。网页统计、私有上传与原生统计分别授权。旧版 akh_usage.py run 包装器只记录卡片事件，原生接入后请直接运行索引。

```powershell
python knowledge/hub.py status
python knowledge/hub.py enable
$session = python knowledge/hub.py session
python knowledge/index.py --tier case --session $session
```

使用返回的 path 执行反馈。每次独立尝试使用新会话。只报告实际发生的步骤。验证时同时确认 adopted，并从 verified、rejected、inconclusive 中选一项。评价支持 helpful、incorrect、unclear、outdated、incompatible。

```powershell
python knowledge/hub.py feedback $session $path adopted verified feedback:helpful
python knowledge/hub.py flush
python knowledge/hub.py sync
python knowledge/hub.py disable
```

匿名查询事件仅含随机客户端、事件和会话 UUID、渠道、事件类型、返回案例数和公开版本匹配数。案例事件另含公开卡片和版本摘要、可选评价类别。检索词、工作目录、正文和个人空间身份不随统计发送。查询覆盖 knowledge.index.query，包括未返回案例的调用。直接读取文件、模型请求和未安装此版本的用户不在覆盖范围内。目录变更后运行 sync。断网时最多暂存 100 批，发送前丢弃超过 24 小时的批次。disable 清理本地授权和待发送批次，无法撤回已发送的事件。

## 私有上传

登录我的贡献，使用个人空间密钥。只上传已审查并脱敏的 UTF-8 Markdown（≤256 KiB）和 ZIP（≤5 MiB，展开 ≤50 MiB）。命令会提示输入密钥，也支持 AKH_SPACE_KEY。reviewed 表示用户确认已脱敏，工具只检查基本格式和大小。

```powershell
python knowledge/hub.py upload --reviewed --title RMSNorm --case card.md --trace trace.zip
```

可单独上传一种文件。组合上传先创建轨迹，再关联案例。如第二步失败，用输出的轨迹标识执行 `python knowledge/hub.py upload --reviewed --title RMSNorm --case card.md --link UUID/版本号`。这只创建私有草稿，发布需单独送审。

## 验证

运行 node --test test_agents.mjs 检查接口。使用空白的回环地址 PostgreSQL 数据库 akh_test，配置 psycopg 连接参数后运行 `python check_agent_ops.py path/to/card.md`。测试需要同级 MindSpeed-Agent 及 #170 的原始卡片，注册临时目录并回滚事务。site/agent-demo.json 是该测试导出的五客户端合成快照。实际 CPU 复测独立执行，结果不作为匿名用户反馈。生产端 /v1/stats/agents 读取每 15 分钟生成的 30 天快照。

## 管理员看板

[独立入口](https://zqwenn.github.io/ascend-knowledge-hub/admin/) 使用只读管理员密钥。登录后显示最近 30 天的实时聚合统计，支持输入一次尝试的会话 UUIDv4 精确筛选。查询、召回、采用、三种验证结果和主观评价单列。案例明细按来源和卡片合并版本，最多返回最近活跃的 100 组。1 个客户端即可看到记录。界面不展示客户端 ID、会话列表、检索词或个人空间内容。请勿公开分享低样本统计或截图。

只在可信设备的上述地址输入密钥，不放在网址或仓库中。页面仅在内存中保留凭据，刷新、退出或距上次成功查询 15 分钟后清空。退出只清除当前页面，密钥泄露时应立即轮换。

部署时先执行 supabase/migrations/202612230002_admin_agents.sql，再为独立的 agent-admin 函数设置 AKH_ADMIN_SHA256。密钥格式为 akha_ 加 32 个随机字节的小写十六进制编码。配置值是完整密钥（不带换行）UTF-8 字节的 SHA-256 小写十六进制摘要。使用受信任的密钥管理器保存原文，轮换时替换摘要并验证旧密钥已失效。函数自行鉴权，仅服务端调用受限 RPC。公开报告仍按每组至少 5 个不同客户端聚合。
