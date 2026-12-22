# 轨迹、案例和回归

[真实实验](https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/ms/170/traces) · [上游 PR](https://gitcode.com/Ascend/MindSpeed-Agent/merge_requests/170) · [单独的模拟使用回放](https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/ms/170/replay)

## RMSNorm 的实验结论

案例正文归 MindSpeed-Agent 管理。先核验原始 run3 至 run6 中 44–47 号种子的三组实现、脚本与门禁摘要、配对计时及中位数。将四条来源记录转为生成器的 evidence.json，用原先审核过的两份 proposal 分别重建 V1 和 V2。两份输出按 LF 规范化后与上游公开版本 b62d0d51、9882674c 对应。文档的修订涉及证据等级和 Markdown。两版推荐同一实现。

同机独立执行回归脚本，先用 FP64 对照核对 CPU FP32 的主形状 1024 × 4096 和尾列 17 × 4097，检查输入未变。主形状预热 8 轮，随机换序后记录 31 轮。dot 是逐行点积加除法。reuse 在新分配的中间结果上原地乘权重。reciprocal 再改用倒数乘法。inverse 参与随机换序，不参与两个主要比较。替换要求精度通过、耗时中位数降低至少 5%、同轮至少胜 22 次。

本次复用方案在四个原种子和四个新种子上全部通过。乘倒数没有一组同时满足门槛。保留除法和复用输出。计时受系统负载影响，不得外推到 NPU、训练、反向传播、任意形状或文档版本间的能力差异。回归不等同于使用侧成功率，实验支持也不自动触发晋级。

## 本地复现

从仓库根目录执行。原环境为 Python 3.12.2、NumPy 2.5.5，贡献端另需 PyYAML。新建独立工作目录。第一遍仅使用前四组做提炼，第二遍重复相同输入并额外测试四组。重复运行使用新目录。运行前审核脚本，禁止自动执行外部轨迹中的命令。

```sh
mkdir -p .local/experiment
W=.local/experiment
python examples/rmsnorm.py "$W/first.json"
python -c "import json,pathlib; p=pathlib.Path('.local/experiment'); (p/'base.json').write_text(json.dumps(json.loads((p/'first.json').read_bytes())[:4]))"
python skills/capture-trajectory/scripts/capture.py "$W/base.json" "$W/train"
python examples/rmsnorm.py "$W/next.json"
python skills/capture-trajectory/scripts/capture.py "$W/next.json" "$W/regression"
python skills/distill-case/scripts/distill.py "$W/train" "$W/out" --regression "$W/regression"
```

实际实验使用 `python examples/rmsnorm.py --history 原实验目录 base.json` 代替第一遍。历史计时、工作目录和原提案不随仓库分发。新复测可验证方案，生成新的证据摘要。不要用新记录冒充历史凭据。普通任务可使用 [工程步骤模式](skills/capture-trajectory/SKILL.md)，以最终 verify 的结果作为验收，保留失败步骤与回退顺序。

## 提炼和贡献

阅读 findings.md 及 report.json。source、repeat、holdout 分别表示提炼来源、同编号复测、新编号复测。编号由采集者保证对应相同输入，不能单凭摘要证明实验独立性。保留实验脚本、参数、采样序列、命令与产物供复核。提炼阶段使用来源样本，回归样本只用于验收。报告给出证据与建议，由 Agent 结合任务上下文补充因果解释和适用条件。

按 [贡献 Skill](skills/contribute-case/SKILL.md) 搜索并生成草稿，使用 evidence.json，按原生模板校验。新增案例需经过源仓审核。修订已收录卡时传入原摘要 --previous，保留原卡标识。对已存在的 PR 使用 status 核对，避免重复提交。

```sh
C=skills/contribute-case/scripts/contribute.py
python "$C" preview ms "$path" card.md --trajectory-report "$W/out/report.json"
python "$C" status ms "$number" "$path" --track
```

## 维护者登记

迁移 `202612210002_trajectories.sql` 后部署 usage 函数。导入器需要 psycopg 和有权读取审核历史、写入三张轨迹表的受信任数据库连接。通过服务端 PG 环境变量配置。不要将管理凭据配置到普通 Skill。首次调用无网络写入，输出摘要供人工审核。仅在获准公开、确认字段与上游证据相符后使用审核过的完整报告摘要。

```sh
python register_trajectory.py ms "$number" "$path" card.md "$W/train" --regression "$W/regression"
python register_trajectory.py ms "$number" "$path" card.md "$W/train" --regression "$W/regression" --publish "$reviewed_digest"
```

导入会重算报告，检查卡片引用、仓库、PR、路径及历史内容摘要。重复导入相同报告幂等。同一轨迹可关联多个版本。公开接口 GET /v1/cards/{卡片摘要}/trajectories 返回最近 12 个已挂接报告。表内不存逐轮样本、命令、会话、用户名、代码或正文。公开前仍要审核变体名、设备与环境值是否可公开。页面的刷新按钮重新查询报告。使用建议由原有统计规则独立计算，样本不足不补零。
