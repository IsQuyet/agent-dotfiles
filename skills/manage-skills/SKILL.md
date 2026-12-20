---
name: manage-skills
description: 安装、更新、迁移、停用、删除或整理本机 Agent Skills 时使用。查找可用技能由 find-skills 处理。
---

全局技能直接安装到 `~/.agents/skills/`，项目技能直接安装到 `<项目>/.agents/skills/`。`~/.agents/library/` 只存放闲置技能；重新启用时，将原目录移到对应作用域。

多个 Agent 共享同一作用域的技能。优先使用客户端原生发现机制，需要兼容时链接整个 `skills/` 目录，避免逐项分发。

第三方技能保留上游原件，必要的客户端适配优先使用独立配置文件。
