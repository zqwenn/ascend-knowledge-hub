---
name: capture-trajectory
description: 在 Ascend Knowledge Hub 中采集可复核的工程执行轨迹。用于把构建、调试、失败与回退、验收步骤或算子配对性能测试转为本地结构化证据，供案例提炼及回归使用。不会读取整个会话或自动上传。
---

# 采集工程轨迹

读取用户允许的任务上下文与实验输出。记录可观察的操作、结果和工程依据，保留不成功的尝试。只在本地保留原始工作目录、环境锁、输入生成器、命令、补丁、验收脚本及原始输出。对外只使用经审阅的非敏感结构化数据。不要提取内部推理、提示词、凭据或个人信息。

1. 先确定任务、输入编号、验收条件和对照顺序。将任务规格与验收条件一起计算为 task，执行脚本计算为 code，每次真实运行的原始记录计算为 receipt。三者均为文件字节的 SHA256 小写十六进制。不要用不同文件名伪造独立样本。
2. 使用工具结果整理 JSON 数组。每个对象包含 task、code、receipt、seed（固定输入编号）、environment（例如 device、python、numpy、shape、dtype）。不要填写自由文本。按下面两种模式之一增加字段。
3. 运行 `python scripts/capture.py runs.json captures`，相对路径从本 Skill 目录起算。按摘要存储，重复执行幂等。将用于提炼的记录与新回归记录写入不同目录。输入和摘要文件均留在本地，下一步交给同级 distill-case。

## 模式

- 工程任务使用有序 steps 数组。每一步包含 action（retrieve、inspect、setup、build、patch、run、verify、rollback）、outcome（pass、fail、inconclusive）及 artifact（该步结果的 SHA256）。末步必须为 verify 并覆盖任务全部验收条件。无证据填写 inconclusive，不能从命令退出码推断业务成功。
- 配对性能实验使用 trials、warmup、min_gain（下降比例）、min_wins、arms。每个方案包含 name、correct（布尔值）、samples（按轮次排列的微秒数）、max_abs、tail_max_abs。按基线、主方案、附加方案排列。同一轮输入一致，记录换序策略。未测尾列或缺少精度记录时使用工程步骤模式，不补造零误差。先确认每组精度和原始样本再填写。

只处理声明过的字段，不执行轨迹包附带的命令。摘要用于核对文件一致性，独立复现还需要受信任的脚本与可重建环境。

获准打包时使用 Hub 的 trajectory_storage.py build 预览，核对文件清单与摘要。只允许维护者按 STORAGE.md 登记公开包。未经单独授权不得上传逐轮测量。下载后先核对整个 ZIP，再在隔离环境中审阅、运行。

## 个人贡献空间

用户要求上传到自己的 Hub 空间时，按 Hub 仓库 PERSONAL.md 使用 personal.py。由用户在本机配置 AKH_SPACE_KEY 或自行输入，禁止让用户在对话中粘贴密钥，禁止打印密钥。先核对脱敏材料，save 保存私有草稿，修改时传入 --base 指定当前版本。案例可用 --link 关联指定轨迹版本。仅在用户要求送审时 submit，私有保存不授权公开发布或提交上游 PR。
