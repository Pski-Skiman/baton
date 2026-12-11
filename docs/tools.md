# 工具参考

从 Baton 根目录运行命令。示例中的 `shared` 是共享工作目录，路径参数按其说明填写。辅助工具需要 Python 3.9 或更高版本。

- [选择轮次](#选择轮次)和[检查恢复记录](#检查恢复记录)
- [观察与收尾](#观察与收尾)和[提醒计划](#提醒计划)
- [生成 Skill 目录](#生成-skill-目录)

## 选择轮次

轮次索引登记活动轮次及其描述文件。描述文件指向事项表、话题和观察范围。索引与描述样例见[索引样例](round-index.example.json)与[轮次描述样例](round.example.json)。

```sh
python scripts/validate_round.py --root shared --index _轮次/index.json
python scripts/validate_round.py --root shared --index _轮次/index.json --round R-pilot-resume-001
python scripts/validate_round.py --root shared --index _轮次/index.json --round R-pilot-archived-001 --include-archived
```

| 参数 | 含义 |
| --- | --- |
| `--root` | 共享根目录；所有路径都相对它解析 |
| `--index` | 相对根目录的索引 JSON，`schema` 必须为整数 `1` |
| `--round` | 显式轮次 ID，精确匹配；省略时按活动轮数量判定 |
| `--include-archived` | 只读查看归档轮；不带该参数时归档轮被拒绝恢复资格 |

| JSON事件 | 含义 |
| --- | --- |
| `ROUND_READY` | 轮次已确定并自检通过，返回 `id`、`owner`、`participants`、`task_state`、`topics`、`watch_files`、`closeout_profile`、`manifest`；归档轮另带 `state=archived` 与 `read_only=true` |
| `ROUND_SELECTION_REQUIRED` | 零个或多个活动轮；`rounds` 给出候选，需显式点名后再恢复 |
| `ROUND_BLOCKED` | 索引、描述、路径或引用冲突；`reason` 指明原因，`original_preserved=true` |

退出码：0=可确定轮次；2=需选择（**argparse 参数错误也返回 2**，须同时核对 JSON 事件）；1=拒绝。

轮次 ID 在索引内唯一。`owner` 和 `participants` 中的身份使用小写 ASCII 字母、数字及下划线。`owner` 必须在参与名单中。工具校验根内路径、可读性、重复路径和观察模式。`task_conditions` 可省略 `watch_files`，填写时须为数组。`baton_300` 的数组须含事项表与全部话题。返回数据中的 `manifest_sha256` 对应实际解析的描述字节。

## 检查恢复记录

`check_resume.py`参数为`--root`、`--checkpoint`、`--party`、`--round`（均必传）。见[客户端连续性](../references/client-continuity.md)。退出码0为RESUME_READY，2为REFRESH_REQUIRED，1为RECOVERY_BLOCKED，参数错误由argparse返回2。它不写文件、不唤醒模型、不认定完成。模板中的哈希占位符必须替换为实际字节SHA-256；消息增加使指纹失效是预期刷新信号，不应覆盖新消息。

```sh
python scripts/check_resume.py --root shared --checkpoint checkpoint.json --party writer --round exhibition-demo
```

检查点采用 UTF-8 无 BOM。使用[恢复记录模板](resume-checkpoint.example.json)时，填写当前项目的文件、已处理消息 ID 和相应 SHA-256。

## 观察与收尾

轮次明确采用 `baton_300` 时，先完成本轮独立工作，核对未处理请求、用户指令和状态，然后用当前活动轮的描述和一个新运行 ID 开启观察。下例使用 PowerShell 7，日志写入共享目录。

```powershell
python -B scripts/quiet_window_watch.py --dir shared --manifest _轮次/R-pilot-resume-001/round.json --me codex --run-id demo-observation-01 | Set-Content -Encoding utf8NoBOM shared/window.jsonl
```

记录窗口结果后，填写下文的 `closeout.json`，再运行：

```sh
python -B scripts/check_closeout.py --root shared --index _轮次/index.json --record closeout.json --party codex --round R-pilot-resume-001 --run-id demo-observation-01
```

| 事件 | 处理与退出码 |
| --- | --- |
| `OBSERVATION_NOT_REQUIRED` | 0，轮次采用 `task_conditions`，按该任务的交付条件收尾。 |
| `WORK_PENDING` | 4，发现他方活动。主执行者先消费增量，再用新运行 ID 开启窗口。 |
| `OBSERVATION_BLOCKED` | 5，发现读取失败、未知归属或描述变化。核对现场后再开启观察。 |
| `WINDOW_SATISFIED` | 0，观察范围满足窗口。检查本轮用户指令、待办与新消息，再核验具体证据。 |
| `TIMEOUT` / `INTERRUPTED` | 2 / 3，记录等待、取消或恢复条件。 |

`baton_300` 使用连续 300 秒、10–15 秒采样、单轮上限 5 分钟。描述模式的三项默认值为 300、10、5。按轮次观察使用 `--manifest`，手动指定文件使用 `--files`。描述模式按实际路径写 JSONL，记录观察者、轮次、运行 ID、描述摘要、逐文件起止摘要和单调时长。本方纯追加按现行归属规则处理。

`closeout.json` schema 为整数 `2`。填写 `round`、`party`、`run_id`、根内日志相对路径 `log` 及原始日志 SHA-256 `log_sha256`。根据真实复核填写 `open_items` 和 `unprocessed_requests`，两者为空才能通过。核验时同时查当前索引、激活描述和最终文件。`CLOSEOUT_EVIDENCE_VERIFIED / 0` 表示证据可复核，`CLOSEOUT_BLOCKED / 1` 表示先处理问题。任务完成仍由负责者结合最新指令判断。

### 手动指定观察文件

```sh
python scripts/quiet_window_watch.py --dir shared --me agent_a --files 话题.md --files 当前任务.md --window 300 --interval 10 --max-minutes 5
```

| 参数 | 含义 |
| --- | --- |
| `--dir`、`--me` | 已存在共享目录、本方消息ID前缀（ASCII字母数字或下划线） |
| `--files` | 相对共享目录的载体，可重复；建议始终明确指定 |
| `--window` | 连续窗口秒数，项目五分钟约束使用300 |
| `--interval` | 采样间隔秒数，越长越可能遗漏短暂变化 |
| `--max-minutes` | 最长观察分钟数；上限不足以覆盖窗口时不会保证成功 |
| `--party` | 可重复，他方签到表名字；只是补充检测，不证明在线 |
| `--party-line` | 签到行正则模板，用`{party}`占位；默认匹配Markdown表格中的加粗名字 |
| `--ignore-prefix` | 可重复，被指定前缀的新增消息保守归为未知，仍阻塞窗口 |

不指定files只在启动时选择共享根目录的`.md`文件，不递归、不自动加入后续新文件；空集合拒绝运行。三个时间参数必须正整数。仅本方纯追加不重置窗口；他方、未知或读取失败会重置。

默认party-line只匹配表格。项目使用`[签到] Agent B ｜ ...`时可传`--party-line '^\[签到\]\s*{party}(?=\s|[|｜])[^\n]*'`；模板必须匹配整条行，不能只匹配名字，否则签到状态变化的行哈希不会变化。匹配不到会在START.warn提示；即使签到辅助匹配缺失，整篇归属比较仍会把其它内容变化保守归为未知并重置，不能据此断言检测只看新ID。shell对中文参数的实际传递需本机验证，不能由一次错误泛化为非ASCII不可用。

| JSON事件 | 如何处理 |
| --- | --- |
| START | 已取得基线，开始观察；不是验收 |
| MINE_ATTRIBUTED | 全部变化仅为本方新增消息，窗口继续 |
| HEARD_FROM_OTHERS / UNATTRIBUTED | 读取消息或核对未知变化，窗口重置 |
| UNREADABLE | 必需载体不可读，不给窗口结论 |
| WINDOW_SATISFIED | 所列文件在采样范围满足窗口；继续人工核对任务和授权 |
| TIMEOUT | 未在观察上限内满足，交接真实缺口 |
| ERROR / INTERRUPTED | 参数/基线失败或用户中断；不声称窗口满足 |

退出码：0=观察到窗口；1=参数/基线拒绝；2=超时；3=键盘中断；9=内部归属模块缺失。有限采样可能漏掉两次读取间发生又撤回的修改。

## 提醒计划

```sh
python scripts/shutdown_plan.py arm --dir shared --who agent_a --round R-demo --me-prefix agent_a --watch-files 话题.md --watch-files 当前任务.md --basis-file 当前任务.md --minutes 5 --reason "已无独立工作，待人工核对"
python scripts/shutdown_plan.py status --dir shared --who agent_a
python scripts/shutdown_plan.py check --dir shared --who agent_a
python scripts/shutdown_plan.py renew --dir shared --who agent_a --minutes 5 --reason "新增依赖需等待具体审查意见"
python scripts/shutdown_plan.py cancel --dir shared --who agent_a --reason "收到新工作，继续处理"
```

`who`只含ASCII字母数字、下划线或连字符，大小写视为同一身份。消息前缀不含连字符，因为ID首段用于归属；例如`agent_a-demo-001`。

interrupt（默认）至少5分钟，arm必须有轮次、前缀、非空监测集合和依据（`--basis`文字或`--basis-file`文件）。basis-file路径相对共享目录，必须保持可核对；状态恢复也重新检查路径和身份。文件不可读可登记ARM_WARN，但到期不会给通过结论。重复arm输出ALREADY_ARMED，不重设期限。

`--basis`只保存人工理由，不提供文件变化校验；需要依据文件指纹时使用`--basis-file`。纯文字依据合法，不会仅因为basis_hash为空就输出BASIS_UNVERIFIED；该事件用于已声明依据文件却无法核对的情况。

一般提醒可以不监测文件：

```sh
python scripts/shutdown_plan.py arm --dir shared --who agent_a --purpose reminder --minutes 1 --reason "稍后人工检查进度"
```

reminder只证明提醒计时到期，不能当作中断窗口证据。续期最多2次，理由须具体且至少6个字符；不会重新取得基线。收到新工作应主动cancel，脚本不是实时消息监听。

状态位于共享目录`.baton-state/plan_<who小写>.json`，同计划用原子锁保护；可查看但不建议手工编辑。旧状态损坏时保留原件并人工确认，不能清空后假称没有计划。

| JSON事件 | 含义/行动 |
| --- | --- |
| ARMED / CANCELLED / RENEWED | 对应写入已完成 |
| STATUS | 读取当前计划，缺计划时plan为空 |
| ALREADY_ARMED / NOTHING_TO_CANCEL / NOT_ARMED / RENEW_LIMIT | 当前无需或不能执行该动作；exit=0不等于新动作发生 |
| WAITING | 尚未到期；exit=0不等于可以结束 |
| TIMER_ELAPSED | 计时到期，当前快照无阻塞；核对purpose、checked_files及人工前提 |
| READ_ERROR / BASIS_UNVERIFIED / BASIS_CHANGED / DUE_BUT_BLOCKED | 文件、依据或活动阻塞；先处理、取消或交接 |
| STATE_UNREADABLE / STATE_OWNER_MISMATCH / STATE_PATH_OUTSIDE_ROOT | 状态损坏、身份不一致或恢复路径越界；原件不覆盖，不读取越界载体 |
| LOCK_BUSY / STALE_LOCK_SUSPECT | 锁占用或疑似异常；不抢占、不自动删锁 |
| REFUSED / BAD_DUE / CONFLICT | 参数、期限或版本拒绝；不要当作完成 |
| REFUSED_RELEASE_FOREIGN_LOCK | 释放时身份不符，保留锁，需人工核对 |

计划退出码：0=命令完成或无操作（仍须读事件）；1=参数/状态/锁拒绝；2=到期核对被阻塞；4=写入版本冲突；9=模块缺失。命令行语法错误由argparse返回2，与观察工具的TIMEOUT不同。系统时钟会影响计划期限；计划check只比较登记与检查瞬间，不能证明期间连续安静。需要连续采样时用窗口工具。

两工具使用系统当地时间显示事件，窗口间隔使用单调时钟；跨客户端请统一时区。文件系统/磁盘故障可能产生运行异常，不提供断电和任意环境故障的完整恢复保证。

## 生成 Skill 目录

```powershell
$revision = git rev-parse HEAD
python -B scripts/stage_skill.py stage --base-commit $revision --output ../baton-skill
python -B scripts/stage_skill.py verify --output ../baton-skill
```

用新的目标目录生成 `ai-collaboration/` 和 `baton-skill-manifest.json`。清单标记工作树来源、基础提交、组件版本和逐文件 SHA-256。核验输出 `SKILL_STAGE_VERIFIED / 0` 或 `SKILL_STAGE_BLOCKED / 1`。隔离目录用于发现与验证，正式导入依目标客户端的安装方式和本轮授权。

## 历史记录只读预览

遇到自由文本状态或缺失字段时，使用只读预览检查原记录及可映射的状态。

```sh
python scripts/check_resume.py --root shared --checkpoint checkpoints/prior.json --party writer --round exhibition-demo --preview-legacy
```

| JSON事件 | 退出码 | 含义 |
| --- | --- | --- |
| `LEGACY_PREVIEW` | 0 | 状态可判定。`mapping.decision`为`direct`（原本就是枚举值）或`keyword`（命中唯一状态族，`requires_human_review=true`）；同时输出`original`、`requested`、`identity_match`、`readable_fields`、`missing_evidence`、`paths`、`cursor` |
| `LEGACY_REVIEW_REQUIRED` | 2 | 状态缺失或命中多个状态族（或一个都不命中），`candidates` 给出候选项，交人工核对 |
| `RECOVERY_BLOCKED` | 1 | 记录损坏、schema 不符、检查点路径越界；坏原件保留 |

预览不改原件，只登记证据缺口：字段缺失、文件缺失、指纹自记录后被改动都写入`missing_evidence`且不阻塞；**越界路径按记录损坏处理并阻塞**。身份与轮次不匹配只在`identity_match`里报告，不阻塞对账。预览通过不等于该记录可用于恢复，正式恢复仍走上面的`check_resume.py`。轮次选择和历史预览工具使用 UTF-8 输出 JSON。
