# 使用统计接入与维护

## 同意与覆盖范围

Hub 网页和 Python 客户端分别授权。网页在「使用统计」开启或关闭。Python 端只有通过适配器调用的检索与明确报告的操作才会上报。三个上游仓库保留自己的发布流程，已有用户安装不会被远程修改。

开启后，使用事件发往新加坡的 Supabase。每条只有随机安装、会话、事件 UUID，公开卡片标识、版本摘要、渠道、事件类型及可选的预定义反馈分类。服务端记录接收时间。无自由文本，不上传文件、提示词、搜索词、硬件信息、账号或路径。网络提供商可能产生常规请求日志。停用清除本地标识和待发队列，不撤回已接收的匿名事件。原始事件及反馈保留 90 天，匿名汇总长期保留。浏览器与各安装独立计数。

## Agent 快速接入

使用 Python 3.11+。阅读并同意以上内容后，在 Hub 检出目录执行以下命令。首次开启会下载公开索引到用户目录。只在需要时用 sync 更新目录。若本地卡片内容与公开摘要不同，跳过这张卡。

```sh
python akh_usage.py enable
python akh_usage.py sync
python akh_usage.py session
```

以下示例使用 Bash。Windows PowerShell 可用 `$sid = py akh_usage.py session`，把命令里的 python 换成 py。每次独立尝试使用新的会话，后续操作沿用同一会话。不要把示例反馈当成真实验证数据运行。

```sh
sid=$(python akh_usage.py session)
python akh_usage.py run ms ../MindSpeed-Agent "$sid" -- python ../MindSpeed-Agent/knowledge/index.py --tier case
python akh_usage.py run cann ../cannbot-knowledge "$sid" -- python ../cannbot-knowledge/.agents/skills/knowledge-query/scripts/knowledge_query.py search --query RMSNorm --platform A3 --json
```

CANNBot 需先按源仓说明构建本地检索索引。命令包装器保留原命令的输出和退出码。只解析 JSON 结果，CANNBot 的 local_path 在客户端转换为源仓相对路径后匹配。MindIE 在已有 Python 调用处用下列方式接入。

```python
import uuid
import akh_usage as usage
session = str(uuid.uuid4())
response = usage.mindie(engine, mindie_repo_root, session, request)
```

短命任务可在任务结束时使用 `usage.observe("ie", root, response, session)` 写本地队列，并运行 `usage.background()`。支持字典及 kb_query 的对象响应。MindIE 以 unit_id 匹配。反馈与采纳通过以下方式接入。

- 通用命令为 `python akh_usage.py report 渠道 仓库根目录 会话UUID 卡片相对路径 事件...`。渠道为 ms、ie、cann。可逐步报告 opened、adopted、verified、rejected、inconclusive 或 feedback:helpful 等，必须先采纳后验证。MindIE 也可传单元 ID。
- MindSpeed 复测明确使用该版本后调用 `usage.outcome("ms",root,path,session,verdict)`，支持 supports、contradicts、inconclusive。MindIE 可用 verified、rejected、inconclusive。每次独立复测单独开会话。
- CANNBot 调用 `usage.cannbot_receipt(root,session,validated_result,bindings)`，使用 retrieval_outcome.py 校验成功的 JSON 和已确认采用的决策 ID 到相对路径映射。not_run 不推断为采纳。反馈函数只入队，调用 `usage.background()` 异步发送。
- 客户端每批最多 50 条，最多保留 100 批。下一次发送或 `python akh_usage.py flush` 重试网络错误，清理超过 24 小时的待发记录。使用 `python akh_usage.py disable` 退出并清除标识。网页失败时只重试一次。

## 接口和统计口径

API 根地址为 `https://szoylewabiewzzkixpea.supabase.co/functions/v1/usage/v1`。GET 接口返回 at 与 data。公开只读 stats/overview、stats/cards、stats/unused、stats/rsi 和 cards/{uid}/stats。POST events/batch 接收 client 和 events 数组，POST feedback 只接收反馈事件。事件字段见下表。

| 字段 | 说明 |
|---|---|
| id、session | 随机 UUID v4，重试沿用原事件 ID |
| card、version | 公开索引的 uid 和 version。源仓加 ID，CANNBot 用路径代替 ID。版本按换行归一化后的正文文件摘要确定 |
| channel | web、ms、ie 或 cann |
| kind | retrieved、opened、source_clicked、adopted、verified、rejected、inconclusive、feedback |
| reason | 仅反馈允许 helpful、incorrect、unclear、outdated、incompatible |

成功返回 accepted 新增事件数。每个客户端在同一次会话内每张卡的每个版本只计一次同类事件及一个验证结论。无效参数、限流和服务异常分别返回 400、429 和 503。匿名客户端可重置标识，仅作为使用信号。反馈不能直接改变源仓等级。

每 15 分钟按 UTC 汇总。单卡分组按近 90 天不同客户端数至少 5 个公开，历史日分组逐日检查。活跃数按 UTC 自然日去重，排行仅计当前版本。采纳率分母为召回会话，分子为其中采纳的会话。成功率只计明确通过和失败。未使用目录至少需要该仓有一个完整采集日。长期未使用需要连续 90 个完整日每天至少 5 个对应 Agent 客户端，不含网页。RSI 比较按内容首次收录顺序，建议由维护者复核。

## 部署和运维

在新的 Supabase 项目按文件名顺序应用 migrations。将独立角色 akh_catalog 配置为可登录且设置随机密码。把该角色的 TLS 数据库连接串保存为 GitHub Actions Secret AKH_DATABASE_URL。此角色只可执行目录登记，不能读取事件。目录同步在一次事务中完成。首次注册后运行一次 `select hub.refresh()`。部署 usage Edge Function，服务端使用内置服务密钥，浏览器只使用函数 URL。换项目时同步替换网页、SDK 的 URL 和函数允许的网页来源。不要公开数据库口令、连接串或服务密钥。

只允许维护者查看 hub.traffic 和 cron.job_run_details。每分钟全局超过 6000 条或客户端超过 180 条时拒绝批次，Edge 日志出现 usage rate limit，按分钟计数保留一天。检查聚合任务最近一次成功时间、接口返回的 at 以及网站同步状态。异常时可暂停写入函数，静态检索独立可用。

## 隔离验收

安装 psycopg[binary]、PyYAML、Playwright 及 Chrome。先生成本地 site/data。设置 PGHOST 为 127.0.0.1、PGDATABASE 为 akh_test，配置测试端口、用户名和密码。测试使用空白 PostgreSQL 和模拟的 anon、authenticated、service_role 角色，不安装 cron。适配器测试需三个与公开索引匹配的检出目录和已构建的 CANNBot 搜索索引。

```sh
python -m unittest discover
python check_usage.py
python check_adapters.py ../MindSpeed-Agent ../cannbot-knowledge ../mindie-agent
python check_dashboard.py
python check_refresh.py
```

数据库验收在事务中运行并回滚。浏览器测试拦截统计 HTTP 请求。禁止将测试数据发往正式服务。

## 贡献生命周期

按顺序执行迁移，部署 usage 函数。目录同步角色 akh_catalog 通过 hub.pending_reviews 和 hub.save_review 读写审核快照。Actions 按 15 分钟计划同步，可手工运行。页面每分钟读取缓存的公开结果，刷新按钮不会触发上游请求。限流或网络失败时保留现场，标记同步延迟。短于轮询间隔的中间提交可能遗漏。GitCode 默认匿名读取。如遇限流，维护者可在 Actions 配置专用只读密钥 AKH_GITCODE_READ_TOKEN。

- POST /v1/lifecycle 只接收 prepared、checked 的摘要或 submitted 的仓库代号与编号。自报时间仅供参考，不证明质量合格。匿名客户端不得写入审核结果。未关联的草稿登记在 30 天后清理。
- lifecycle.py 从固定的三个公开源仓核对 PR、提交、卡片摘要与审核元数据。GitCode 文档门禁仅识别当前提交时间之后的指定机器人通知，GitHub 显示审核计数。页面展示最近 200 条候选记录。PR 合入且索引命中相同卡片和版本后关联统计，保留历史版本。改写合入导致摘要不符时需人工复核。
- GET /v1/stats/lifecycle 返回已核对记录。统计复用既有 90 天窗口、5 客户端门槛与 RSI 规则。贡献登记不会产生使用事件。hub.lifecycle_signals 保留达到公开门槛和触发建议的时间。修订时沿用同一卡片标识，下一版按实际收录顺序比较。
- 复现 #170 需要空白的本地 akh_test 库和与 check_usage.py 相同的角色及 psycopg 环境。设置 PGHOST=127.0.0.1、PGDATABASE=akh_test 及本地凭据，运行 `python check_lifecycle.py`。输入为 fixtures 中两次公开快照。假设每次修订都单独合入，用合成事件验证版本关联和建议后回滚。输出应与 site/rmsnorm-replay.json 相同。测试拒绝远端数据库。
