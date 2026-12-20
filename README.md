# agent-dotfiles

个人 Agent 工作环境。仓库直接放在用户主目录的 `.agents` 下。共享规则和角色职责各维护一份，安装工具生成各平台的入口。项目自己的目标、资源调度、工单制度和验收要求留在项目中。

## 接入与更新

需要 Git、Python 3.12+，以及所需的客户端。新设备上将仓库克隆为 `~/.agents`，进入该目录执行：

```sh
python -X utf8 scripts/dotfiles.py install
python -X utf8 scripts/dotfiles.py check
```

`install` 只新增缺失项，检测到已有文件需要替换时停止。如果机器原来已有 `.agents`，先核对并保留本机内容，在空目录检出候选进行比较，避免覆盖本机资产。

日常修改规则、角色或拉取仓库更新后，进入 `~/.agents` 执行：

```sh
python scripts/dotfiles.py sync
```

`sync` 对照上次成功安装的本机摘要检查所有目标。遇到外部手改、删除、受管清单变更或缺失基线时停止，先核对差异。通过后只备份、更新有变化的文件，校验全部入口，再记录新基线。内容一致时不写入，不产生备份。同步只处理本机入口，Git 提交和推送另行处理。

首次替换旧配置或处理冲突时，先决定是否把手改保留到源文件。确认以仓库版本为准后按以下步骤操作：

1. `python -X utf8 scripts/dotfiles.py plan` 列出差异，核对目标位置、原件与候选内容。
2. `python -X utf8 scripts/dotfiles.py apply <预览标识>` 重新核对预览，备份原件和候选，逐项安装。期间暂停其他对同一批文件的写入。
3. `python -X utf8 scripts/dotfiles.py check` 核对文件与技能目录链接，一致时返回 0，有差异时返回 1。用新会话检查客户端加载情况。
4. 如需回退，使用创建备份时的工具版本运行 `python -X utf8 scripts/dotfiles.py restore <snapshot-目录名>`。恢复原文件内容，移除本次创建且仍匹配的入口；遇到后续手改时停止。安装中断后可使用回执完整的快照。可能留下空目录。

默认使用各客户端标准配置目录。可在子命令前加 `--home <已存在的隔离目录>` 演练；要验证整个技能库，演练目录中也应有完整仓库副本。快照位于本机 `.agents/backups/agent-dotfiles/`，只用于恢复生成的入口。技能原件和规则源由 Git 管理。

## 维护边界

- `rules/` 集中维护用户级规则。`AGENTS.md` 是三端共享正文，Codex 直接使用这份内容；Claude Code 和 Antigravity 分别追加 `CLAUDE.md` 和 `GEMINI.md` 的专属约定。
- `roles/` 保存角色正文。修改规则或角色后运行 `sync`，再开启新会话。工具在本机 `.agents/.dotfiles-state.json` 保存受管内容摘要，恢复快照时一并回退；后台没有自动同步。
- `skills/` 是共享启用目录。Claude Code 复用已有正确链接，空白环境在 Windows 创建目录联接，其他系统创建符号链接。已有独立目录或指向其他位置的链接需要用户核对。
- 本地与第三方技能原件纳入版本管理，停用的技能留在 `library/`。个别技能包含原设备路径或额外依赖，按实际机器确认。自动更新另行规划。
- Orca 托管的技能随 Orca 提供。工具状态、备份、缓存、账号、凭据、权限与会话历史不随仓库分发。生成的角色 Skill 也由 Git 忽略。

## 角色入口

普通会话按当前请求工作。长期角色由用户指定：`lead` 负责项目推进和验收，`consultant` 负责独立分析与平级讨论。任务角色按单项委托工作：`implementer` 负责实现，`reviewer` 负责独立审查和复核，`researcher` 负责只读取证。工具权限和实际隔离由宿主提供。

- 角色 Skill 名称为 `role-` 加角色标识，如 `/role-consultant`。各客户端的调用和上下文恢复能力有差异，身份丢失时重新指定。
- Antigravity CLI 提供五个可选主会话角色，例如 `agy --agent lead`；仅三个任务角色开放原生子代理委派。
- Claude Code 提供三个原生任务角色，长期角色使用显式 Skill 或会话启动提示词。
- Codex 使用共享规则和角色 Skill，保留既有原生代理设置。

`python -B -X utf8 scripts/test_dotfiles.py -v` 在临时目录验证文件契约、链接、冲突保护和恢复。模型行为、权限效果与会话恢复另行评估。
