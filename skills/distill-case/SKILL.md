---
name: distill-case
description: 从 capture-trajectory 记录提炼案例、反例和适用边界，用历史输入与新输入做回归，对已有案例提出补证或修订建议，并将结构化证据交给 contribute-case。用于提炼成功经验、定位失败模式及复核 RSI 建议。
---

# 从轨迹提炼案例

将 capture-trajectory、distill-case、contribute-case 放在同一 skills 目录。以本 Skill 为工作目录运行 Python 3.11+。

1. 读取原始实验和验收条件。按任务摘要、环境和对照顺序分组。同组保持相同代码，回归组允许代码变化。检查输入编号、运行独立性以及是否存在遗漏的失败样本。使用 contribute-case 的 search 对问题、路径及标题查重。
2. 执行 `python scripts/distill.py captures output --regression reruns`。没有回归时省略最后两个参数。使用新输出目录。读取 findings.md、report.json、evidence.json，核对相邻方案的差异、胜次、失败步骤和边界。不得以次要对照替换主结论。
3. candidate 表示生成候选，counterexample 表示保留反例，scope 表示收窄适用范围，more_tests 表示补证，revise 表示本轮回归失败。supported 要求同输入和新输入全部通过，表示实验支持当前主方案。对单任务的独立复现、知识质量和晋级仍要单独审查。
4. 从证据和用户上下文撰写问题、前置条件、最小改动、反例、验证和回退。若已有相同结论则沿用原卡，仅补充新证据。仅在符合场景时创建新卡。失败或不确定结果必须作为边界或反例表述。
5. 调用 contribute-case。MindSpeed 新卡将 evidence.json 传给 draft，按生成器请求生成 proposal 并再次 draft。其他仓及已有卡用源仓格式修订。每个来源的 resource 应保留在卡片 sources 或 provenance.evidence_refs 中。preview 和 pr 都加 `--trajectory-report output/report.json`。检验来源摘要，人工核对结论。未获发布授权时停在本地预览。
6. 已登记 PR 用 status --track 读取 hub.trajectory、当前审核与使用建议。如果标为 pending_sync，先等待版本核对。经授权后由 Hub 维护者使用 register_trajectory.py 从轨迹重新计算并登记摘要。比较两类建议的证据，若用户侧出现失败，保留失败记录并重新采集。不得将回归样本当作用户事件，也不得自动合并或晋级。

检查已复核回传的实验建议，若为 review，保留失败样本并分析边界。可用已审阅的脱敏包执行 reproduce.py verify 重算证据，再用支持的运行器独立重测。回传必须单独获得授权。

## 个人贡献空间

用户要求上传到自己的 Hub 空间时，按 Hub 仓库 PERSONAL.md 使用 personal.py。由用户在本机配置 AKH_SPACE_KEY 或自行输入，禁止让用户在对话中粘贴密钥，禁止打印密钥。先核对脱敏材料，save 保存私有草稿，修改时传入 --base 指定当前版本。案例可用 --link 关联指定轨迹版本。仅在用户要求送审时 submit，私有保存不授权公开发布或提交上游 PR。
