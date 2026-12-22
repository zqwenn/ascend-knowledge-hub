# 轨迹包与复现

本文的发布命令用于正式公共证据。上传和修改个人材料请直接打开[我的贡献](https://zqwenn.github.io/ascend-knowledge-hub/#space)，不需要数据库账号或管理密钥。参见[个人空间](PERSONAL.md)。

[查看 #170 的下载与回传记录](https://zqwenn.github.io/ascend-knowledge-hub/#lifecycle/ms/170/storage) · [下载脱敏包](https://szoylewabiewzzkixpea.supabase.co/storage/v1/object/public/akh-reviewed-traces/9fdd6705aa8026ea7b7eef42f7d12216bbc58643779acf33abaf87db2047a94c.zip)

本包包含 4 条历史记录、8 条复测记录、逐轮微秒样本、精度结果、输入生成器、执行脚本、环境要求、摘要清单和报告。未打包原始会话、用户目录、数据库凭据或上游卡片正文。RMSNorm 适配器支持重跑。其他协议先支持离线核对证据与重算报告，新增可执行适配器需在仓库中单独审查。

## 下载与验证

从 Hub 复制摘要。Windows 可用 Get-FileHash，Linux 可用 sha256sum。也可在 Hub 仓库执行以下命令，摘要不符时拒绝保存。

```sh
python trajectory_storage.py download 9fdd6705aa8026ea7b7eef42f7d12216bbc58643779acf33abaf87db2047a94c rmsnorm.zip
python -m zipfile -e rmsnorm.zip clean
cd clean
```

核对来源并审阅代码。用空目录和独立虚拟环境，处理不受信任的代码还应使用无凭据的隔离沙箱。仅重算历史报告时无需 NumPy。运行前两步会验证包内文件和完整报告是否匹配。脚本不会自动回传。

```sh
python -I reproduce.py verify
# Python 3.12.2
python -I -m pip install --only-binary=:all: -r requirements.txt
python -I reproduce.py run
```

查看 run/samples.json、run/assessment.json 和 run/return.json。若同意公开经复核的结果，单独执行以下命令。再次复测用 --out 指定新目录，提交时传入相同目录。

```sh
python -I reproduce.py submit
```

请求只含报告、清单与运行的摘要及 8 行数值。每行依次为种子、dot / reuse / reciprocal 的中位微秒数、两项对照的配对胜次和精度位掩码（依次为 1、2、4）。未发送逐轮数组。时间戳由服务端记录。相同运行重试去重。与其他人共享原始测量用于复核前，请自行检查其内容和授权。

## 权限与回传

- 只有审核后的公开材料可以进入 akh-reviewed-traces。对象名为 ZIP 的 SHA256，上传关闭覆盖。公开桶允许知道地址的任何人下载，无需登录。公开后已下载副本无法撤回。
- Edge Function 的 GET /v1/packages/{报告摘要} 返回该报告最新的归档和已复核结果。POST /v1/reproductions 接收自愿回传，校验字段、样本顺序、数值范围、包绑定和速率。无账号认证，运行摘要用于去重，不能证明身份、执行环境或真实性。未复核记录不公开，后续有效提交触发清理超过 30 天的待复核记录。
- 数据库表启用 RLS，anon、authenticated 和目录同步角色均不能直接改写回传。函数使用服务端 service_role 调用受限 RPC，审批只通过维护者受信任的数据库连接完成。管理凭据不会写入页面、ZIP、Skill 或客户端配置。
- 复核时人工检查原始测量来源。服务端根据门槛计算通过数。已支持的报告获得全通过的已审核回传后进入 reproduced。任一已审核回传出现主方案失败则进入 review 并提示复查。实验等级与原始报告、用户统计和上游晋级分开。页面展示最近 20 次已核对回传。
- 参考 [Supabase Storage 桶权限](https://supabase.com/docs/guides/storage/buckets/fundamentals) 与 [标准上传](https://supabase.com/docs/guides/storage/uploads/standard-uploads)。

## 维护者登记

先按 [轨迹登记说明](TRAJECTORIES.md) 注册对应 PR 版本和实验报告，执行数据库迁移并部署 usage 函数。仅在可信工作区使用 psycopg 的 PG 环境变量和服务端 SUPABASE_SERVICE_ROLE_KEY。当前项目地址固定，首次发布时自动创建仅允许 5 MiB 以内 ZIP 的公开桶。打包器只从结构化采集和固定脚本列表构建，禁止递归上传整个工作目录。构建后仍需逐项检查可公开性，特别是环境、变体名称与实验值。

```sh
python trajectory_storage.py build ms 170 "$path" card.md train --regression reg --out preview.zip
python trajectory_storage.py build ms 170 "$path" card.md train --regression reg --publish "$reviewed_zip_sha256"
```

下载并核对已发布对象后才会登记。复核使用经授权取得的本次 run 目录，实际使用 samples.json 和 return.json。检查环境、执行脚本摘要、输入编号、重复历史记录与回传结果。管理员确认原始实验来源后执行以下命令。禁止运行回传方提供的未知脚本。

```sh
python trajectory_storage.py approve "$reviewed_zip_sha256" run
```

报告既有版本不会因回传自动重写。出现反例时，用 capture-trajectory 采集失败条件，再走 distill-case、contribute-case 与上游审核。
