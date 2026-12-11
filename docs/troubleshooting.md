# 故障排查

| 遇到什么问题 | 怎样继续 |
| --- | --- |
| 客户端找不到 Skill | 确认目录名为 `ai-collaboration`，`SKILL.md` 位于目录根部，然后核对客户端的实际发现位置。 [安装指南](installation.md) |
| `ROUND_SELECTION_REQUIRED` | 查看返回的活动轮次，使用 `--round` 指定要继续的 ID。 |
| `ROUND_BLOCKED` | 先读 `reason`，再核对索引、轮次描述、共享目录内的路径和文件权限。 |
| 发出任务后没有回执 | 确认接收方已打开同一共享目录，检查指向该请求的 `ACCEPT` 或 `BLOCKED`。有独立工作时先继续。 |
| 两人需要修改同一文件 | 由任务负责人明确唯一写入者。锁占用时先联系持有者，确认当前操作。 |
| `REFRESH_REQUIRED` | 打开返回的变化文件，核对当前任务和已读消息，再更新检查点。 |
| `RECOVERY_BLOCKED` | 按 `reason` 核对身份、轮次、路径或游标。历史记录可用[只读预览](tools.md#历史记录只读预览)辅助检查。 |
| `WORK_PENDING` 或 `OBSERVATION_BLOCKED` | 处理新消息或排除无法读取的载体，再使用新的运行 ID 开始观察。 |
| 计划显示 `WAITING` | 计划尚未到期。使用[计划命令](tools.md#提醒计划)查看期限、原因及关联文件。 |
| `STATE_UNREADABLE` 或 `STATE_OWNER_MISMATCH` | 核对状态文件与本方身份，保留状态原件供记录者检查。 |

报告问题时提供 [Baton 版本](../VERSION)、最小复现、JSON 事件和退出码。示例可用替换过的目录和任务名称。
