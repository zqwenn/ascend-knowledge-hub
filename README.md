# Ascend Knowledge Hub

[打开站点](https://zqwenn.github.io/ascend-knowledge-hub/) · [更新记录与手动触发](https://github.com/zqwenn/ascend-knowledge-hub/actions/workflows/sync.yml)

社区维护的只读跨仓索引。知识正文、版本和审批权归各自源仓。Hub 不维护知识副本，不提供修改原仓或自动发布案例的接口。条目指向被索引提交中的原始文件。修订和贡献请到对应源仓办理。

| 源仓与扫描目录 | 明确案例口径 |
| --- | --- |
| [MindSpeed-Agent](https://gitcode.com/Ascend/MindSpeed-Agent) · `knowledge/cases` | Case Study，Reference 单列 |
| [CANNBot Knowledge](https://gitcode.com/cann/cannbot-knowledge) · `knowledge` | 路径位于 cases 子目录，或类型为 Case Study。API、Runbook 和优化指南不自动归为案例 |
| [MindIE Agent](https://github.com/mindie-agent/mindie-agent) · `corpora/nodes` | 递归索引所有领域的 mindie-graded-unit/1，按 ID 去重，按原类型和层级展示。corpora/evidence 下的 JSON 文件单独计数，不计入知识单元或明确案例 |

## 个人空间

[我的贡献](https://zqwenn.github.io/ascend-knowledge-hub/#space) · [上传、版本管理、跨设备访问和送审](PERSONAL.md)

可通过 GitHub 登录或个人密钥管理空间。登录后可绑定原密钥对应的空间，上传自己的轨迹包和案例。保存新版本无需维护者操作。既有公开证据保留原始摘要，公开收录继续按源仓规则办理。

## 脱敏轨迹包

[下载与复现 #170](https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/ms/170/storage) · [上传、审核与权限](STORAGE.md)

经单独授权的轨迹包可以公开逐轮样本。复现者可在本地验证后自愿回传数值摘要，维护者复核后更新实验建议。

## 轨迹采集与回归

[查看 RMSNorm #170 真实回归](https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/ms/170/traces) · [复现步骤与登记说明](TRAJECTORIES.md)

将 [capture-trajectory](skills/capture-trajectory/SKILL.md)、[distill-case](skills/distill-case/SKILL.md) 和 contribute-case 三个目录并排安装。原始样本保存在本地，经维护者审核的结构化结果进入 Hub。回归与匿名用户统计各自计数。

## 从当前会话贡献案例

[contribute-case Skill](skills/contribute-case/SKILL.md) 支持 MindSpeed-Agent、CANNBot Knowledge 和 MindIE Agent。将整个 `skills/contribute-case` 目录放到 Codex 技能目录，或直接指定该 SKILL.md 的路径。依赖 Python 3.11+、PyYAML、Git，发布需要相应的 GitCode 或 GitHub 身份。

> 使用 $contribute-case，从刚才的 RMSNorm 实验中提取一条可复现的结论。核对原始样本、查重和脱敏后，先给我看草稿。

追加“提交到对应源仓并返回 PR 链接”即可授权发布。卡片由源仓审核，合入后按索引周期收录。MindSpeed 新卡使用上游生成器，其他格式由 Agent 依照源仓模板编写。查重按关键词筛选后由 Agent 核对语义。Skill 不需要开启使用统计。

## 自愿参与使用统计

[使用统计](https://zqwenn.github.io/ascend-knowledge-hub/#usage) · [案例演进](https://zqwenn.github.io/ascend-knowledge-hub/#rsi) · [Agent 接入、数据库与验收](USAGE.md)

网页与各 Agent 默认均关闭事件采集。网页在「使用统计」勾选授权，取消即停止。匿名客户端数按安装或浏览器统计，无法代表自然人数。未接入的调用、离线阅读和历史使用无法追溯。

## 工作方式

- GitHub Actions 每小时第 7、22、37、52 分钟检查公开默认分支，也可用 Run workflow 触发。GitHub 调度和 CDN 可能延迟。浏览器每分钟获取一次已发布的索引状态，刷新按钮只检查已发布版本，页面检查时间与后台检查源仓的时间分开显示。清单请求超过 10 秒或索引下载超过 25 秒时中止本轮，保留已加载的结果，可立即重试。只下载摘要发生变化的仓库索引。
- 更新时在临时目录读取 Git 提交，解析 Markdown 头部，略过模板、README 与 index。只将卡片标识、内容摘要、标题、路径、ID、分类、状态、层级、硬件标注、证据等级、引用存在标记及来源版本等索引字段和源仓许可发布到 Pages。正文、引用地址、原始实验和用户数据不写入 Hub。构建产物位于 `site/data/`，不提交 Git。
- 源仓无变化时复用上次发布并通过 SHA256 核对的索引。某仓失败时沿用上次索引并标明快照。无可恢复索引时停止整次发布，保留已有站点。超过一小时未成功检查也显示快照。
- 按源仓和文件路径计数。跨仓关联按标题、文件名的规范化词表匹配。只展示两个以上仓库命中的主题，属于检索线索，不判定技术等价或合并条目。
- 评估按仓展示外部来源字段、硬件条件、跨仓主题的标注覆盖率。来源只判断字段有值，未逐条验证引用有效性。没有标注不等于错误或缺少实测。Hub 不替源仓判定案例技术质量或版本晋级。

## 本地运行

使用 Git 和 Python 3.12。在项目根目录运行以下命令。

```sh
python -m pip install PyYAML==6.0.3
python -m unittest discover -v
python sync.py
python -m http.server 8080 --directory site
```

若本地有对应检出，也可在三个仓库分别执行 `git fetch origin HEAD`，随后在 Hub 中运行 `python sync.py --local ..`。读取 FETCH_HEAD，不读取未提交修改。首次运行后访问 http://localhost:8080/ 。

源仓许可随索引提供，请查阅站点「同步状态」。本项目不是昇腾官方服务。


## 增量更新

与上次成功索引的提交按路径比较，记录新增、移除和索引字段发生变化的条目数。纯正文变化也会改变内容摘要并计入版本更新。重命名按移除和新增计。第一次成功接入无对照版本。

已开放 GitHub repository_dispatch 事件 `upstream-changed`。有 Hub 授权的上游维护者可从自己的发布流程发出事件，提前触发检查。事件体不提供仓库地址或执行指令，Hub 始终只读取配置的三个仓库。默认使用定时轮询，无须向上游写入任何内容。

## 贡献追踪

[查看 RMSNorm #170 真实审核记录](https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/ms/170) · [隔离库模拟回放](https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/ms/170/replay)

向 Skill 明确提出“登记贡献并跟踪审核”即可使用可选的 `--track`。对于已经发布的 PR，可单独登记。

```sh
python skills/contribute-case/scripts/contribute.py status ms 170 knowledge/cases/ops/case-rmsnorm-dot-cpu.md --track
```

[数据来源、权限与复现方法](USAGE.md#贡献生命周期)
