# 我的贡献

[打开个人空间](https://zqwenn.github.io/ascend-knowledge-hub/#space)

## 用户操作

1. 选择「使用 GitHub 登录」，确认 GitHub 显示的应用与账号。首次登录会新建个人空间，后续按 GitHub 数字 ID 找回已绑定的空间。未配置登录应用时仍可使用个人密钥。
2. 上传脱敏 ZIP，或新建案例并导入 UTF-8 Markdown。选择目标源仓，案例可引用自己空间中同仓的指定轨迹版本。上传前检查日志、密钥、路径和授权。私有 ZIP 按文件保存，服务不会解压、执行或自动判定其可复现性。
3. 「更新轨迹包」可以替换 ZIP，也可只改标题和所属仓库。「编辑案例」可以改正文、标题与关联。每次保存新增版本。可以下载历史版本，或以旧版为基础创建新修订。若版本已变化，先备份编辑内容再刷新。关联不会自动指向最新版本。
4. 「提交审核」只授权审核指定版本。关联的轨迹包需要另行送审。排队时可以撤回，已经下载的副本无法撤回。审核结果和反馈出现在版本旁。送审、审核通过均不会自动合入源仓，也不会自动进入公开统计。请按源仓审核流程贡献，使用已核对的版本登记 [正式轨迹包](STORAGE.md)。
5. 每个空间的初始配额为 200 个版本、50 MiB，包含历史文件。单个 ZIP 最多 5 MiB，案例最多 256 KiB。为控制共享免费资源，当前个人区总量限制为 512 MiB。每分钟最多 30 次创建、60 次上传预检，按整个服务计数。请保留本地备份，页面暂不提供永久删除功能。

## 绑定已有空间

登录 GitHub 后，选择「绑定已有空间」，输入原个人密钥并核对当前账号。绑定会打开已有空间，原文件、版本和审核记录不变。每个空间只能绑定一个 GitHub 账号。一个账号可绑定多个空间，用下拉框切换。不要使用他人的密钥。绑定不会自动撤销旧密钥，也不支持自行转移已绑定的空间。需要替换 CLI 凭据时，在目标空间选择「生成或更换密钥」。

登录使用 GitHub App OAuth 授权码和 PKCE。浏览器会校验一次性 state，登录挑战 10 分钟后过期。服务端使用 GitHub 用户接口验证数字 ID，不存储 GitHub 令牌。Hub 自己的会话最长 8 小时，页面凭据只在内存中保留，刷新或关闭后重新登录。使用「退出」会撤销当前会话。无需向 Hub 提供 GitHub 密码、个人访问令牌或仓库权限。

## 身份与边界

密钥方式的凭证由服务端生成，含 256 位随机数。凭证代表该空间的读写权限，不绑定实名或邮箱。任何拿到密钥的人都能以所有者身份操作。未绑定 GitHub 且没有备份时无法自行找回。更换密钥会让旧密钥失效。与公开轨迹包不同，个人内容保存在私有桶 akh-personal。旧的社区案例和他人的内容不能认领或覆盖。

Edge Function 接收 HTTPS Authorization Bearer 凭证，仅向数据库传递摘要。通过空间身份、条目和修订号共同核对权限。数据库使用 RLS 和受限 RPC，普通客户端不能直连修改表或指定对象路径。管理凭据只在服务端与受信任管理环境使用。私有表示不向公众与其他用户开放，并非端到端加密。具有基础设施管理权限的管理员仍具备访问能力。

## Agent 和命令行

在 Hub 仓库执行 Python 3.11+。默认通过隐藏输入读取个人密钥，也可由本机密钥管理器向单个进程注入 AKH_SPACE_KEY。不要将密钥作为命令参数或写进版本库。下列命令里的 ID 要替换为保存结果中的实际 UUID。

```sh
python personal.py list
python personal.py save trace ms run.zip --title "RMSNorm seed 44–51"
python personal.py save case ms case.md --title "RMSNorm 输出复用" --link TRACE_ID/1
python personal.py save trace ms rerun.zip --title "补充复测" --base TRACE_ID/1
python personal.py save case ms revised.md --title "补充复测条件" --base CASE_ID/1 --link TRACE_ID/2
python personal.py read TRACE_ID/2 downloaded.zip
python personal.py submit CASE_ID/2
python personal.py withdraw CASE_ID/2
```

## GitHub 登录配置（仅站点维护者）

先应用 github 数据库迁移并部署 space 函数。使用已连接项目的 Supabase CLI，运行 python setup_github.py --cli 指向可执行文件的路径。只在站点管理者的本机运行，打开程序输出的本机地址，用 zqwenn 注册登录应用。回调会验证注册账号，并把 AKH_GITHUB_CLIENT_ID 和 AKH_GITHUB_CLIENT_SECRET 写入该项目的 Edge Secrets。服务只监听回环地址，成功或一小时后退出。不要将凭据提交到仓库或粘贴到聊天中。

已有 OAuth 应用可以用 --existing 在本地交互输入。授权回调地址必须为 https://zqwenn.github.io/ascend-knowledge-hub/ 。更换部署域名或项目时同步修改前端、Edge 和注册工具中的地址及账号约束。详见 [GitHub 应用注册流程](https://docs.github.com/en/apps/sharing-github-apps/registering-a-github-app-from-a-manifest) 和 [用户授权流程](https://docs.github.com/en/apps/creating-github-apps/authenticating-with-a-github-app/generating-a-user-access-token-for-a-github-app)。

## 部署和审核

执行 personal 数据库迁移，创建私有桶 akh-personal，允许 application/zip 和 text/plain，大小限制 5242880 字节。不要授予客户端桶读写策略。部署 space 函数，其自定义凭证由函数自行鉴权。正式发布流程与个人区使用不同的桶。运行 node --test test_space.mjs，使用一次性本地 akh_test 库运行 python check_space.py 检查权限隔离。

审核端使用受信任的 PG 连接和 psycopg，下载还需 SUPABASE_SERVICE_ROLE_KEY。审核工具只处理 pending 版本，下载会复核摘要，禁止直接执行未经审查的文件。对审核结果再核对版本与摘要，返回简短说明。

```sh
python review_personal.py queue
python review_personal.py download ASSET_ID 2 review.zip
python review_personal.py returned ASSET_ID 2 SHA256 "请补充依赖锁和失败样本"
python review_personal.py accepted ASSET_ID 2 SHA256 "证据已核对，可继续提交源仓审核"
```

returned 与 accepted 是两种独立选择。审核工具不拥有自动发布逻辑。
