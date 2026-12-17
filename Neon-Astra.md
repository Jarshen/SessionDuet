# Neon × Astra 配对

从 [协作台.cmd](协作台.cmd) 打开统一面板，见[使用说明](协作台使用说明.md)。默认由 Neon 在 Antigravity App 主持项目，Astra 在 Codex Desktop 独立实施。可在[本组任务与分工](协作台使用说明.md#本组任务与分工)另定。Opus 配对也在同一界面管理，两个后台可独立运行。

## 本机准备状态

客户端为 Google Antigravity App 2.40.0、CLI 1.5.27。当前使用 App 的 [Sidecars](https://antigravity.google/docs/sidecars/) 和 [项目 Hooks](https://antigravity.google/docs/hooks/)。App 接收原会话消息，Codex 优先用[项目钩子在当前回合取件](协作台使用说明.md#两种配对的差别)，不可用时走原生队列。登录、选模型、批准命令仍由各自客户端管理。无需配置 API 密钥、远程访问或关闭安全提示。

首次使用时，在准备长期使用的工作台根目录运行 `python -B -X utf8 daily/neon_install.py enable`，然后重新启动 Antigravity。个人配置的 sidecars.ccbridge-neon.enabled 控制这个后台扩展。需要停用时从工作台根目录运行以下命令，再核对 App 扩展状态。它只停用这一项，保留历史。

    python -B -X utf8 daily/neon_install.py disable

重新启用时把 disable 换成 enable。扩展随 Antigravity 启动，拥有当前用户的本地权限，勿让不可信人员修改工作台脚本。原生消息采用本机命令行参数，队列和会话记录可能留存明文。不要在消息中包含凭据、私用原料或未授权数据。

## 首次配对与联调

1. 先在协作台「新建配对」选择 Neon 和项目。在 Antigravity App 登录。按[官方桌面端指引](https://antigravity.google/docs/getting-started/)，在 New Project 中添加相同的本地文件夹。模型选 Neon。在新聊天内发送“只确认 SessionDuet 配对准备状态，暂不执行项目”。若客户端要求，核对本项目的 PreInvocation 命令。它登记主会话编号、模型和时间，配对启用后才提供分工与发信方式并记录版本，不记录用户提示正文。
2. 在 Astra 栏按名称、目录或编号查找任意目录的专用 Codex Desktop 会话。选择后核对两个目录和会话尾号。Astra 草稿只确认目录，首次来信附带分工全文，项目补充文件可选。按当前工单执行。不要使用已配对 Opus 的会话。已有配对在右上角“更换会话”中管理。确认配对本身不会发出任务。参见[跨目录配对](协作台使用说明.md#跨目录配对)与[修改分工](协作台使用说明.md#修改分工)。
3. 用无关数据验证。在 Neon 会话要求它向 Astra 发一个随机数，请对方加 7 回信。让 Neon 在收到后自行继续，在原会话说出计算结果。核对两端会话 ID、消息编号和结果。再由 Astra 主动发起一次，验证空闲时的反向唤醒。实际收到并回复才能认定通过。
4. 项目材料须按工单核定数据范围。完成双向联调、账号与材料授权核实后再启动真实任务。待启动工单不表示允许把本地资料发送给 Google。

## 发信与排障

同一 Neon 项目可以同时连接多组不同的聊天。在原配对点「··· → 在此目录新建配对」，选择另外两条会话。配对和投递按两端会话编号区分，详见[同目录多组配对](协作台使用说明.md#同目录多组配对)。

在项目工作区配置的 ccbridge MCP 只提供 send_to_astra。参数为 hook 提示的本端 conversation_id 和正文 text，重试可提供原 message_id。工具不接收收件人、可执行命令或文件名。客户端自行管理是否批准此工具。未加载时可使用下方命令。

Windows 10 环境没有 Antigravity 原生 Auto。App 2.40 在 Windows 对完整命令逐字匹配，信件内容变化会影响允许规则。建议保留 Request Review，只按实际用途授权专用工具。参见 [Google 终端沙箱说明](https://antigravity.google/docs/sandbox/) 和 [权限规则](https://antigravity.google/docs/permissions/)。

在本机 Astra 会话使用以下命令，目录按实际项目替换。Neon 在项目目录使用同一脚本并附加由 hook 提示的 --neon 会话编号。由双方自己执行，用户无需转发。

    python -B -X utf8 "<工作台目录>/daily/neon.py" --folder "<Neon 项目目录>" send --text "短正文"

每次发送返回本地编号。需要重试同一封信时使用 --id 原编号。状态不明请先核对，避免重复发送。长材料留在授权范围内，用相对路径说明版本与对照条件。桥仅投递文字，不自动搬运文件。

- 已提交表示原生客户端接受命令或 Astra 已执行回合内取件。可在投递详情区分两者，另查原聊天核对回复和完成情况。
- [Astra 自动唤醒](协作台使用说明.md#neon-来信与-astra-自动唤醒)默认按组开启。新信滞留 30 秒、目标空闲且队列仅含本组已核实来信时，桥可请求打开原会话一次。可能切换前台窗口，可在该组的「···」菜单关闭。只有查到原信进入会话，才显示「Astra 已收件」。
- 暂停阻止后续投递，已进入原生队列的消息仍可能到达。解除配对保留旧记录，未决会阻止解绑。错误或超时不自动重发。核对原会话后才能手动结束异常记录。
- 切换其他模型、Astra 同时被原桥占用、扩展离线时先检查配对。恢复 Neon 后在原聊天发一条无关消息刷新登记。
- 配对记录在运行版 daily/data/neon/routes.json，扩展心跳在同目录 status.json。项目的 .ccbridge/mail.sqlite3 保存消息，.agents/hooks.json 只在本项目登记会话。不要提交本机运行数据。
- 这是单机同一 Windows 用户下的协作工具，配对编号用于避免误投，不能防范有本机文件写权限的恶意进程。不要把不可信目录接入工作台。

## 验证

从工作台根目录运行 python -B -X utf8 daily/test_neon.py -v。覆盖隔离、会话匹配、并发、断线与重复提交。单元测试中的原生投递使用替身，真实 GUI 验收按上方步骤单独记录。
