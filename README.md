# agent-dotfiles

个人 Agent 工作环境。仓库放在 `~/.agents`，规则、角色和技能原件由 Git 管理。新设备已有同名目录或客户端配置时，先核对并保留本机内容，再合并接入。

## 用户级规则

Claude Code 和 Antigravity 各接入一次。日常只改 `rules/AGENTS.md`（共享）或对应的客户端规则，开新会话加载。拉取和回退规则也无需同步。

`~/.claude/CLAUDE.md`：

```markdown
@~/.agents/rules/AGENTS.md
@~/.agents/rules/CLAUDE.md
```

`~/.gemini/GEMINI.md`：

```markdown
@[Shared Rules](~/.agents/rules/AGENTS.md)
@[Antigravity Rules](~/.agents/rules/GEMINI.md)
```

Codex 暂时保留本机 `~/.codex/AGENTS.md`，共享规则的后续变化不会自动传入。

## 技能

`skills/` 存放启用的技能，`library/` 存放停用的技能。Antigravity 和 Codex 直接发现共享技能。Claude Code 使用指向 `~/.agents/skills` 的目录链接。首次接入时，确认 `~/.claude` 已存在且 `~/.claude/skills` 路径空缺，再按系统创建一次：

- Windows PowerShell：`New-Item -ItemType Junction -Path "$HOME/.claude/skills" -Target "$HOME/.agents/skills"`
- macOS / Linux：`ln -s "$HOME/.agents/skills" "$HOME/.claude/skills"`

本地与第三方技能原件随仓库维护。Orca 托管技能、工具状态、备份、缓存、账号、凭据、权限与会话历史留在本机。

## 角色

普通会话按当前请求工作。长期角色由用户指定：`lead` 负责项目推进和验收，`consultant` 负责独立分析与平级讨论。任务角色按单项委托工作：`implementer` 负责实现，`reviewer` 负责独立审查和复核，`researcher` 负责只读取证。工具权限和实际隔离由宿主提供。

角色正文只改 `roles/`。首次接入角色、修改或拉取角色更新后，在仓库根目录运行 `python -X utf8 scripts/roles.py`（Python 3.12+）。脚本只生成角色入口，新增时直接写入，替换前显示差异并请求确认。要保留的手改先合入角色源。只查看差异可加 `--check`。

- 共享手动 Skill：`role-` 加角色标识，如 `/role-consultant`。生成目录由 Git 忽略。
- Antigravity CLI：五个角色均可作为主会话，例如 `agy --agent lead`；仅三个任务角色开放原生子代理委派。
- Claude Code：提供三个原生任务角色，长期角色使用显式 Skill 或会话启动提示词。
- Codex：使用共享角色 Skill，保留既有原生代理设置。

## 许可

本仓库原创的规则、角色、脚本、文档及三个原创技能（`decision-audit`、`manage-skills`、`windows-storage-audit`）采用 MIT 许可证。第三方技能及其附带材料沿用各自的版权声明和许可条件。
