# 快速开始

用 [展览短文示例](examples/exhibition/)体验一轮分工与审查。撰写方交付短文，审查方核对开放时间和地点，撰写方根据审查更新任务状态。

## 找到本轮任务

在 Baton 根目录运行下面的命令。它读取示例里的轮次索引和描述文件。

```sh
python scripts/validate_round.py --root docs/examples/exhibition --index index.json --round exhibition-demo
```

成功时事件为 `ROUND_READY`，返回的 `task_state` 为 `tasks.md`，`topics` 包含 `topic.md`。案例中的共享目录内容如下。

| 文件 | 打开后能看到什么 |
| --- | --- |
| [index.json](examples/exhibition/index.json) 和 [round.json](examples/exhibition/round.json) | 当前轮次、参与者、事项表和话题路径 |
| [tasks.md](examples/exhibition/tasks.md) | 负责人、验收条件和最新状态 |
| [topic.md](examples/exhibition/topic.md) | 请求、接单、交付和审查回执 |
| [intro.md](examples/exhibition/intro.md) | 实际交付的展览短文 |
| [handoff.md](examples/exhibition/handoff.md) | 接手时要看的结果、下一步和恢复位置 |

## 用这套流程做自己的任务

1. **准备共享目录。** 在参与者都能访问的位置，按示例新建轮次索引、轮次描述、事项表和空白话题。为轮次设置唯一 ID，在事项表写清目标、负责人和完成条件。
2. **在两端打开协作。** 按[安装指南](installation.md)准备 Skill。请两位参与者读取同一个共享目录的轮次、任务表和定向消息。确认谁负责写交付物、谁负责审查。
3. **发出请求并接单。** 按 [话题里的消息格式](examples/exhibition/topic.md)追加 `TASK`。对方接受后用 `ACCEPT` 引用该请求。多人写话题时，按[共享写入约定](../references/checklists.md)使用短时锁。
4. **提交成果并审查。** 撰写方在 `RESULT` 中给出文件位置和自查结果。审查方打开实际文件，在 `REVIEW` 中写清核对范围和发现。负责人处理发现后更新任务表。
5. **记录交接。** 给出已完成内容、剩余工作、下一动作、需要谁、恢复位置和待核对事项。采用 `baton_300` 的轮次按[观察与收尾](tools.md#观察与收尾)完成窗口检查。此示例采用 `task_conditions`，以短文和审查回执作为交付条件。

## 换会话继续

先从轮次索引找到同一轮，打开事项表和最近交接。对照自己的已读消息位置，读后续请求，并核查已有成果。用示例的[检查点](examples/exhibition/checkpoint.json)试一次恢复：

```sh
python scripts/check_resume.py --root docs/examples/exhibition --checkpoint checkpoint.json --party writer --round exhibition-demo
```

`RESUME_READY` 表示检查点能找到对应的文件和消息，并显示下一动作。实际使用时，先核对恢复结果和当前任务，再继续工作。遇到 `REFRESH_REQUIRED`，按[检查恢复记录](tools.md#检查恢复记录)重新查看变动的文件。
