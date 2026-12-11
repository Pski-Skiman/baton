# 安装 Baton Skill

Skill 目录名为 `ai-collaboration`。它包含 `SKILL.md`、`scripts/`、`references/` 和 `docs/`。项目中的任务表和话题放在参与者共用的工作目录里。

## 生成 Skill 目录

在 Baton 源码根目录运行以下 PowerShell 命令。输出目录使用一个尚未创建的路径。

```powershell
$revision = git rev-parse HEAD
python scripts/stage_skill.py stage --base-commit $revision --output ../baton-skill
```

成功时输出 `SKILL_STAGE_VERIFIED`。生成的 `../baton-skill/ai-collaboration/` 是可安装的 Skill 目录，旁边的 `baton-skill-manifest.json` 记录源提交和文件指纹。复制或传递整个生成目录后，可用 `python scripts/stage_skill.py verify --output ../baton-skill` 校验文件。

## 添加到客户端

| 客户端 | 操作 |
| --- | --- |
| Codex | 将 `ai-collaboration/` 放到目标项目的 `.agents/skills/` 下。在该项目的会话中选择该 Skill。 [Codex Skill 说明](https://developers.openai.com/codex/skills) |
| GitHub Copilot | 将完整目录放到目标项目的 `.github/skills/` 下，再从项目会话调用。 [Copilot Skill 说明](https://docs.github.com/en/copilot/concepts/agents/about-agent-skills) |
| 其他客户端 | 按客户端的 Skill 导入或发现方式添加完整目录。支持直接读文件的客户端也可在任务中明确指定 `SKILL.md`。 |

确认会话发现的是目标项目的 `ai-collaboration/SKILL.md`。然后给它共享目录和轮次 ID，让它回报实际选中的事项表和话题。[快速开始](quickstart.md)提供可直接练习的轮次。
